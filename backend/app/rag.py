"""RAG: extract -> chunk -> embed -> store in ChromaDB -> search."""
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import chromadb
from chromadb.config import Settings
from google.genai import types
from pypdf import PdfReader

from .config import (CHROMA_DIR, CHUNK_OVERLAP, CHUNK_SIZE, EMBED_BATCH, EMBED_MODEL,
                     EMBED_WORKERS, TOP_K, UPLOAD_DIR, client, retry_call)

# gemini-embedding-2 has no task_type (the task is written into the text instead) and
# returns ONE combined vector per request, so we send one text per request.
EMBED_V2 = "embedding-2" in EMBED_MODEL

# Persistent vector DB on disk; "cosine" = compare vector direction, not length.
# The collection name contains the embedding model: vectors from different models are NOT
# comparable, so changing EMBED_MODEL automatically starts a fresh, empty collection.
_chroma = chromadb.PersistentClient(path=str(CHROMA_DIR), settings=Settings(anonymized_telemetry=False))
collection = _chroma.get_or_create_collection(
    "documents-" + re.sub(r"[^a-zA-Z0-9._-]", "-", EMBED_MODEL), metadata={"hnsw:space": "cosine"})


def extract_pages(path: Path):
    """Return [(page_number, text)]. TXT files count as a single page 1."""
    if path.suffix.lower() == ".pdf":
        reader = PdfReader(str(path))
        return [(i + 1, page.extract_text() or "") for i, page in enumerate(reader.pages)]
    return [(1, path.read_text(encoding="utf-8", errors="replace"))]


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP):
    """Sliding window: each chunk starts (size - overlap) chars after the previous one."""
    text = " ".join(text.split())  # collapse whitespace/newlines
    chunks, step = [], size - overlap
    for start in range(0, len(text), step):
        piece = text[start:start + size].strip()
        if piece:
            chunks.append(piece)
        if start + size >= len(text):
            break  # the last window already reached the end
    return chunks


def _format(text: str, task_type: str, title):
    """gemini-embedding-2: the task goes into the text. Older models use task_type instead."""
    if not EMBED_V2:
        return text
    if task_type == "RETRIEVAL_QUERY":
        return f"task: search result | query: {text}"
    return f"title: {title or 'none'} | text: {text}"


def _embed_request(texts, task_type: str, title):
    """One API request. Each text is wrapped in its own Content."""
    contents = [types.Content(parts=[types.Part.from_text(text=_format(t, task_type, title))]) for t in texts]
    kwargs = {} if EMBED_V2 else {"config": types.EmbedContentConfig(task_type=task_type)}
    res = retry_call(client.models.embed_content, model=EMBED_MODEL, contents=contents, **kwargs)
    return [e.values for e in (res.embeddings or [])]


def _embed_one(text: str, task_type: str, title):
    got = _embed_request([text], task_type, title)
    if len(got) != 1:
        raise RuntimeError(f"Embedding API returned {len(got)} vectors for 1 text.")
    return got[0]


def embed(texts, task_type: str, title=None):
    """Return exactly one vector per text (or raise a clear error).
    task_type = RETRIEVAL_DOCUMENT or RETRIEVAL_QUERY."""
    if EMBED_V2:
        with ThreadPoolExecutor(max_workers=EMBED_WORKERS) as pool:  # keeps the input order
            return list(pool.map(lambda t: _embed_one(t, task_type, title), texts))
    vectors = []
    for i in range(0, len(texts), EMBED_BATCH):
        batch = texts[i:i + EMBED_BATCH]
        got = _embed_request(batch, task_type, title)
        if len(got) != len(batch):  # API merged the batch into one vector -> one request per text
            got = [_embed_one(t, task_type, title) for t in batch]
        vectors.extend(got)
    if len(vectors) != len(texts):
        raise RuntimeError(f"Embedding count mismatch: {len(vectors)} vectors for {len(texts)} texts.")
    return vectors


def ingest(filename: str, path: Path) -> int:
    """Index one file. Re-uploading the same name replaces the old chunks."""
    collection.delete(where={"file": filename})
    docs, metas, ids = [], [], []
    for page, text in extract_pages(path):
        for idx, chunk in enumerate(chunk_text(text)):
            docs.append(chunk)
            metas.append({"file": filename, "page": page, "chunk_index": idx})
            ids.append(f"{filename}-p{page}-c{idx}")
    if not docs:
        raise ValueError("No extractable text found (scanned PDF?).")
    t0 = time.perf_counter()
    vectors = embed(docs, "RETRIEVAL_DOCUMENT", title=filename)
    print(f"[rag] embedded {len(docs)} chunks of {filename} in {time.perf_counter() - t0:.1f}s")
    collection.add(ids=ids, documents=docs, metadatas=metas, embeddings=vectors)
    return len(docs)


def search(query: str, k: int = TOP_K):
    """Embed the query, return the k most similar chunks."""
    if collection.count() == 0:
        return []
    qvec = embed([query], "RETRIEVAL_QUERY")[0]
    res = collection.query(query_embeddings=[qvec], n_results=min(k, collection.count()),
                           include=["documents", "metadatas", "distances"])
    hits = []
    for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
        hits.append({"file": meta["file"], "page": meta["page"], "text": doc,
                     "score": round(1 - dist, 3)})  # cosine distance -> similarity
    return hits


def list_documents():
    metas = collection.get(include=["metadatas"])["metadatas"]
    counts = {}
    for m in metas:
        counts[m["file"]] = counts.get(m["file"], 0) + 1
    return [{"name": n, "chunks": c} for n, c in sorted(counts.items())]


def delete_document(name: str) -> bool:
    name = os.path.basename(name)
    existed = any(d["name"] == name for d in list_documents())
    collection.delete(where={"file": name})
    f = UPLOAD_DIR / name
    if f.exists():
        f.unlink()
    return existed
