"""Central settings + the shared Gemini client + retry helper."""
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors as genai_errors

# Repo root = backend/app/config.py -> parents[2]
BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")          # .env at repo root
load_dotenv(BASE_DIR / "backend" / ".env")  # or inside backend/

# ---- Models: set LLM_MODEL / EMBED_MODEL in .env (defaults below) ----
CHAT_MODEL = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")
EMBED_MODEL = os.getenv("EMBED_MODEL", "gemini-embedding-2")

# ---- RAG settings ----
CHUNK_SIZE = 800      # characters per chunk
CHUNK_OVERLAP = 150   # characters shared between neighbouring chunks
TOP_K = 4             # chunks retrieved per query
EMBED_BATCH = 50      # texts per embedding request (gemini-embedding-001 only)
EMBED_WORKERS = 8     # parallel requests (gemini-embedding-2 embeds one text per request)

# ---- Agent settings ----
# Optional speed-up for Gemini 3 models: set THINKING_LEVEL=low (or minimal) in .env. Empty = model default.
THINKING_LEVEL = os.getenv("THINKING_LEVEL", "").strip()
MAX_AGENT_STEPS = 5   # hard stop for the tool-calling loop

# ---- Paths ----
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
CHROMA_DIR = DATA_DIR / "chroma"
TASKS_DB = Path(os.getenv("TASKS_DB", DATA_DIR / "tasks.db"))
MCP_SERVER_PATH = BASE_DIR / "mcp_server" / "server.py"
for d in (DATA_DIR, UPLOAD_DIR, CHROMA_DIR):
    d.mkdir(parents=True, exist_ok=True)

# ---- Gemini client (one shared instance) ----
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
client = genai.Client(api_key=GEMINI_API_KEY or "missing-key")


def retry_call(fn, *args, max_tries=5, **kwargs):
    """Call fn; on 429 (rate limit) or 503 (overloaded) wait 1s, 2s, 4s... and retry."""
    delay = 1.0
    for attempt in range(max_tries):
        try:
            return fn(*args, **kwargs)
        except genai_errors.APIError as e:
            retryable = getattr(e, "code", None) in (429, 503)
            if not retryable or attempt == max_tries - 1:
                raise
            print(f"[gemini] error {e.code}: waiting {delay:.0f}s, then retry {attempt + 2}/{max_tries}")
            time.sleep(delay)
            delay *= 2  # exponential backoff
