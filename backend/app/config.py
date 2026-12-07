"""Central settings + the shared OpenAI client."""
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

# Repo root = backend/app/config.py -> parents[2]
BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")          # .env at repo root
load_dotenv(BASE_DIR / "backend" / ".env")  # or inside backend/

# ---- Models: set LLM_MODEL / EMBED_MODEL in .env (defaults below) ----
DEFAULT_CHAT_MODEL = "gpt-6-luna"                # cheap, fast, supports function calling
DEFAULT_EMBED_MODEL = "text-embedding-3-small"   # 1536 numbers per text, $0.02 per 1M tokens
CHAT_MODEL = os.getenv("LLM_MODEL", DEFAULT_CHAT_MODEL).strip() or DEFAULT_CHAT_MODEL
EMBED_MODEL = os.getenv("EMBED_MODEL", DEFAULT_EMBED_MODEL).strip() or DEFAULT_EMBED_MODEL

# An old .env may still contain the Gemini model names. OpenAI would answer "model not found",
# so fall back to the OpenAI defaults and say so.
if CHAT_MODEL.lower().startswith("gemini"):
    print(f"WARNING: LLM_MODEL={CHAT_MODEL} is a Gemini model. Using {DEFAULT_CHAT_MODEL}. Update your .env.")
    CHAT_MODEL = DEFAULT_CHAT_MODEL
if EMBED_MODEL.lower().startswith("gemini"):
    print(f"WARNING: EMBED_MODEL={EMBED_MODEL} is a Gemini model. Using {DEFAULT_EMBED_MODEL}. Update your .env.")
    EMBED_MODEL = DEFAULT_EMBED_MODEL

# ---- RAG settings ----
CHUNK_SIZE = 800      # characters per chunk
CHUNK_OVERLAP = 150   # characters shared between neighbouring chunks
TOP_K = 4             # chunks retrieved per query
EMBED_BATCH = 100     # texts per embedding request (OpenAI accepts a list and keeps the order)

# ---- Agent settings ----
MAX_AGENT_STEPS = 5       # hard stop for the tool-calling loop
AGENT_DEADLINE = 90       # seconds: the whole chat request must finish before the phone gives up (120s)
CALL_TIMEOUT = 30         # seconds: one single OpenAI request (the SDK retries 429/5xx/timeouts twice)
# Optional speed-up for reasoning models: REASONING_EFFORT=low (or minimal) in .env. Empty = model default.
REASONING_EFFORT = os.getenv("REASONING_EFFORT", "").strip()

# ---- Paths ----
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
CHROMA_DIR = DATA_DIR / "chroma"
TASKS_DB = Path(os.getenv("TASKS_DB", DATA_DIR / "tasks.db"))
MCP_SERVER_PATH = BASE_DIR / "mcp_server" / "server.py"
for d in (DATA_DIR, UPLOAD_DIR, CHROMA_DIR):
    d.mkdir(parents=True, exist_ok=True)

# ---- OpenAI client (one shared instance) ----
# The SDK already retries 429 (rate limit), 5xx and timeouts with exponential backoff, so no
# hand-written retry loop is needed. The timeout stops a hung request from blocking the app.
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
client = OpenAI(api_key=OPENAI_API_KEY or "missing-key", timeout=CALL_TIMEOUT, max_retries=2)
