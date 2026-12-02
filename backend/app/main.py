"""FastAPI app: upload docs, list/delete docs, chat with the agent, list tasks."""
import os
import sqlite3
import traceback

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import rag
from .agent import run_agent
from .config import GEMINI_API_KEY, TASKS_DB, UPLOAD_DIR
from .mcp_client import McpSession

app = FastAPI(title="AI Knowledge Assistant")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

if not GEMINI_API_KEY:
    print("WARNING: GEMINI_API_KEY is not set. Put it in .env (repo root) and restart.")


def require_key():
    """Fail early with a clear message instead of a confusing Gemini error."""
    if not GEMINI_API_KEY:
        raise HTTPException(500, "GEMINI_API_KEY is not set on the server. "
                                 "Put it in .env (repo root) and restart uvicorn.")


class ChatRequest(BaseModel):
    message: str


@app.get("/health")
def health():
    return {"status": "ok", "gemini_key_set": bool(GEMINI_API_KEY)}


@app.get("/mcp/check")
async def mcp_check():
    """Starts the MCP server and lists its tools. Open this in a browser to debug MCP."""
    try:
        async with McpSession() as m:
            return {"ok": True, "tools": await m.list_tools()}
    except Exception as e:
        raise HTTPException(502, str(e))


@app.post("/upload")
def upload(file: UploadFile = File(...)):
    require_key()
    name = os.path.basename(file.filename or "").strip() or "upload"  # strip any path
    ext = os.path.splitext(name)[1].lower()
    ctype = (file.content_type or "").lower()
    if ext not in (".pdf", ".txt"):
        # Some phones send a name without extension; fall back to the content type.
        if ctype == "application/pdf":
            name += ".pdf"
        elif ctype.startswith("text/"):
            name += ".txt"
        else:
            raise HTTPException(400, f"Unsupported file type (name='{name}', type='{ctype or 'unknown'}'). "
                                     "Only .pdf and .txt are supported.")
    data = file.file.read()
    if not data:
        raise HTTPException(400, "The uploaded file is empty.")
    path = UPLOAD_DIR / name
    path.write_bytes(data)
    try:
        chunks = rag.ingest(name, path)
    except ValueError as e:
        path.unlink(missing_ok=True)
        raise HTTPException(400, str(e))
    except Exception as e:
        traceback.print_exc()  # full error in the server terminal
        path.unlink(missing_ok=True)
        raise HTTPException(502, f"Indexing failed: {e}")
    return {"file": name, "chunks": chunks}


@app.get("/documents")
def documents():
    return rag.list_documents()


@app.delete("/documents/{name}")
def delete_document(name: str):
    if not rag.delete_document(name):
        raise HTTPException(404, "Document not found.")
    return {"deleted": name}


@app.post("/chat")
async def chat(req: ChatRequest):
    require_key()
    if not req.message.strip():
        raise HTTPException(400, "Message is empty.")
    try:
        return await run_agent(req.message)
    except Exception as e:
        traceback.print_exc()  # full error in the server terminal
        raise HTTPException(502, f"Agent error: {e}")


@app.get("/tasks")
def tasks():
    if not TASKS_DB.exists():
        return []
    conn = sqlite3.connect(TASKS_DB)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT id, title, due_date, created_at FROM tasks ORDER BY id DESC")
        return [dict(r) for r in rows]
    except sqlite3.OperationalError:  # table not created yet
        return []
    finally:
        conn.close()
