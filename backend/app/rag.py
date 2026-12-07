"""RAG: extract -> chunk -> embed -> store in ChromaDB -> search."""
import os
import re
import time
from pathlib import Path

import chromadb
from chromadb.config import Settings
from pypdf import PdfReader

from .config import CHROMA_DIR, CHUNK_OVERLAP, CHUNK_SIZE, EMBED_BATCH, EMBED_MODEL, TOP_K, UPLOAD_DIR, client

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


def embed(texts):
    """Return exactly one vector per text (or raise a clear error).
    OpenAI takes a list of texts in one request and returns one vector per text, in order."""
    vectors = []
    for i in range(0, len(texts), EMBED_BATCH):
        batch = texts[i:i + EMBED_BATCH]
        res = client.embeddings.create(model=EMBED_MODEL, input=batch)
        vectors.extend(d.embedding for d in sorted(res.data, key=lambda d: d.index))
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
    vectors = embed(docs)
    print(f"[rag] embedded {len(docs)} chunks of {filename} in {time.perf_counter() - t0:.1f}s")
    collection.add(ids=ids, documents=docs, metadatas=metas, embeddings=vectors)
    return len(docs)


def reindex_uploads():
    """After switching EMBED_MODEL the new collection is empty, but the original files are still in
    data/uploads. Index every file that is not in the collection yet, so nobody has to re-upload."""
    have = {d["name"] for d in list_documents()}
    for f in sorted(UPLOAD_DIR.glob("*")):
        if f.suffix.lower() in (".pdf", ".txt") and f.name not in have:
            try:
                print(f"[rag] re-indexing {f.name} with {EMBED_MODEL} ...")
                ingest(f.name, f)
            except Exception as e:  # one bad file must not stop the server from starting
                print(f"[rag] could not re-index {f.name}: {e}")


def search(query: str, k: int = TOP_K):
    """Embed the query, return the k most similar chunks."""
    if collection.count() == 0 or not query.strip():
        return []
    qvec = embed([query])[0]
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