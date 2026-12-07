"""FastAPI app: upload docs, list/delete docs, chat with the agent, list tasks."""
import asyncio
import logging
import os
import socket
import sqlite3
import time
import traceback
from contextlib import asynccontextmanager

import openai
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import rag
from .agent import run_agent
from .config import CHAT_MODEL, EMBED_MODEL, OPENAI_API_KEY, TASKS_DB, UPLOAD_DIR
from .mcp_client import McpSession

class _HideHealth(logging.Filter):
    """The phone checks /health regularly. Hide those lines so the terminal stays readable.
    Set LOG_HEALTH=1 in .env to see them again."""
    def filter(self, record):
        return "GET /health" not in record.getMessage()


if not os.getenv("LOG_HEALTH"):
    logging.getLogger("uvicorn.access").addFilter(_HideHealth())


def friendly(e: Exception) -> str:
    """Turn an OpenAI SDK error into a message a person can act on."""
    if isinstance(e, openai.AuthenticationError):
        return "OpenAI rejected the API key (401). Check OPENAI_API_KEY in .env and restart uvicorn."
    if isinstance(e, openai.RateLimitError):
        if "insufficient_quota" in str(e):
            return ("OpenAI says this key has no credit left (insufficient_quota). "
                    "Add prepaid credit at platform.openai.com > Billing. A ChatGPT subscription is separate.")
        return "OpenAI rate limit reached (429). Wait a few seconds and try again."
    if isinstance(e, openai.NotFoundError):
        return (f"OpenAI cannot find a model (404). Check LLM_MODEL={CHAT_MODEL} and "
                f"EMBED_MODEL={EMBED_MODEL} in .env. Details: {e}")
    if isinstance(e, openai.APITimeoutError):
        return "OpenAI did not answer in time. Try again."
    if isinstance(e, openai.APIConnectionError):
        return "Cannot reach api.openai.com from the computer running the backend. Check its internet connection."
    return str(e)


def lan_ip() -> str:
    """The IP of this computer on the Wi-Fi (the address the phone must reach)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))  # no data is sent; this only picks the right network card
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


@asynccontextmanager
async def lifespan(app):
    ip = lan_ip()
    print("\n" + "=" * 64)
    print(" AI Knowledge Assistant backend is running")
    print(f" Chat model: {CHAT_MODEL} | Embedding model: {EMBED_MODEL}")
    print(f" OpenAI key set: {bool(OPENAI_API_KEY)}")
    print(f" TEST FROM YOUR PHONE: open  http://{ip}:8000/health  in Safari")
    print(" If that page does not load, the app cannot connect either")
    print(" (same Wi-Fi? firewall? VPN? did your computer's IP change?)")
    print("=" * 64 + "\n")
    if OPENAI_API_KEY:  # index files that are on disk but missing from the (new) vector collection
        asyncio.get_running_loop().run_in_executor(None, rag.reindex_uploads)
    yield


app = FastAPI(title="AI Knowledge Assistant", lifespan=lifespan)


@app.middleware("http")
async def log_slow_and_writes(request: Request, call_next):
    """Print how long writes and slow requests take (so you can see where time goes)."""
    t0 = time.perf_counter()
    response = await call_next(request)
    dt = time.perf_counter() - t0
    if request.method != "GET" or dt > 1.0:
        print(f"[api] {request.method} {request.url.path} -> {response.status_code} in {dt:.1f}s")
    return response

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

if not OPENAI_API_KEY:
    print("WARNING: OPENAI_API_KEY is not set. Put it in .env (repo root) and restart.")


def require_key():
    """Fail early with a clear message instead of a confusing OpenAI error."""
    if not OPENAI_API_KEY:
        raise HTTPException(500, "OPENAI_API_KEY is not set on the server. "
                                 "Put it in .env (repo root) and restart uvicorn.")


class ChatRequest(BaseModel):
    message: str


@app.get("/health")
def health():
    return {"status": "ok", "openai_key_set": bool(OPENAI_API_KEY),
            "chat_model": CHAT_MODEL, "embed_model": EMBED_MODEL}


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
        raise HTTPException(502, f"Indexing failed: {friendly(e)}")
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
        raise HTTPException(502, f"Agent error: {friendly(e)}")


@app.delete("/tasks/{task_id}")
def delete_task(task_id: int):
    if not TASKS_DB.exists():
        raise HTTPException(404, "Task not found.")
    conn = sqlite3.connect(TASKS_DB)
    try:
        cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        conn.commit()
        deleted = cur.rowcount
    finally:
        conn.close()
    if not deleted:
        raise HTTPException(404, "Task not found.")
    return {"deleted": task_id}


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
