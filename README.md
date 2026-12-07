# AI Knowledge Assistant

Mobile app (Expo / React Native) + FastAPI backend that demonstrates **LLM, Agentic AI, RAG, MCP and a Vector DB**.
Upload PDF/TXT documents, ask questions (answers cite file + page), and let an AI agent create tasks or fetch the current time through an **MCP server**.

## Architecture

```
 Expo app (Chat | Documents)
        |  HTTP/JSON
        v
 FastAPI  ──/upload──>  RAG: pypdf -> chunk(800/150) -> OpenAI embeddings -> ChromaDB (cosine)
    |
    └─/chat──> Agent loop (max 5 steps, OpenAI function calling)
                  |-- search_documents ──> ChromaDB top-4 chunks (query embedding)
                  |-- create_task ──────┐
                  └-- get_current_datetime ┤   MCP client (stdio)
                                          v
                              mcp_server/server.py (FastMCP)
                                  |-- create_task -> SQLite tasks.db
                                  └-- get_current_datetime (Asia/Kolkata)
```

## Tech stack
Expo (JS) · FastAPI · Python 3.11 · OpenAI (default `gpt-6-luna` + `text-embedding-3-small`, set in `.env`; openai SDK) · ChromaDB · pypdf · official `mcp` SDK (FastMCP, stdio) · SQLite.
Model names come from `LLM_MODEL` / `EMBED_MODEL` in `.env`; any OpenAI chat model with function calling works (e.g. `gpt-6.1-terra`), and `text-embedding-3-large` works as the embedding model.

## Setup

### 1. Backend (Windows + Mac)
Get a key at https://platform.openai.com/api-keys and add a little prepaid credit (Billing). The API is billed separately from ChatGPT.

**Mac / Linux**
```bash
cp .env.example .env          # then put OPENAI_API_KEY in .env
cd backend
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
**Windows (PowerShell)**
```powershell
copy .env.example .env        # then put OPENAI_API_KEY in .env
cd backend
py -3.11 -m venv .venv ; .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
Check: open http://localhost:8000/health -> `{"status":"ok","openai_key_set":true,...}`.
`--host 0.0.0.0` is required so your phone can reach it.

### 2. Find your LAN IP
- Windows: `ipconfig` -> "IPv4 Address" (e.g. 192.168.1.5)
- Mac: `ipconfig getifaddr en0` (Wi-Fi)

In normal Expo LAN mode the app **auto-detects** your computer's IP, so you don't need to edit anything.
Only for `--tunnel`, ngrok or a deployed backend: set `MANUAL_BASE_URL` at the top of `mobile/src/api.js` (e.g. `'https://xxxx.ngrok-free.app'`).
Phone and computer must be on the **same Wi-Fi**. Test from the phone's Safari: `http://<LAN-IP>:8000/health` must show `"status":"ok"`.
iPhone: Settings -> Expo Go -> turn ON **Local Network**, otherwise requests hang.

**Windows firewall (port 8000)** (admin PowerShell):
```powershell
netsh advfirewall firewall add rule name="FastAPI 8000" dir=in action=allow protocol=TCP localport=8000
```
Mac: allow incoming connections for Python when prompted.

### 3. Mobile (Expo Go)
Install **Expo Go** on your phone (Play Store / App Store).
```bash
cd mobile
rm -rf node_modules package-lock.json .expo      # Windows: rmdir /s /q node_modules .expo & del package-lock.json
npm install expo@latest
npx expo install react react-native expo-constants expo-document-picker expo-status-bar   # picks versions that match your Expo SDK
npx expo install --fix
npx expo start -c           # scan the QR code with Expo Go (Android) or Camera app (iOS)
```
If the phone can't connect to the dev server (different network / corporate Wi-Fi): `npx expo start --tunnel`.
If Expo Go says the SDK version is unsupported, use the Expo Go version matching your SDK (see https://expo.dev/go).

### Fallback: backend unreachable from the phone -> ngrok
```bash
ngrok http 8000        # copy the https://xxxx.ngrok-free.app URL
```
Set `MANUAL_BASE_URL` in `mobile/src/api.js` to that URL (no trailing slash) and reload the app.

## Environment variables
| Var | Required | Meaning |
|---|---|---|
| `OPENAI_API_KEY` | yes | OpenAI API key (platform.openai.com) |
| `LLM_MODEL` | no | Chat model (default `gpt-6-luna`) |
| `EMBED_MODEL` | no | Embedding model (default `text-embedding-3-small`). Changing it starts a new index; files already in `data/uploads` are re-indexed automatically at startup. |
| `REASONING_EFFORT` | no | `minimal` / `low` / `medium` / `high` for faster answers on reasoning models |
| `LOG_HEALTH` | no | Set to `1` to print `/health` lines in the terminal (hidden by default) |
| `DATA_DIR` | no | Folder for Chroma, uploads, tasks.db (default `<repo>/data`) |

## API
| Method | Path | Description |
|---|---|---|
| GET | `/health` | Liveness + whether the key is set |
| POST | `/upload` | multipart `file` (.pdf/.txt) -> extract, chunk, embed, store |
| GET | `/documents` | Indexed documents with chunk counts |
| DELETE | `/documents/{name}` | Remove a document's vectors and file |
| POST | `/chat` | `{"message": "..."}` -> `{answer, sources[], steps[]}` |
| GET | `/tasks` | Tasks stored by the MCP `create_task` tool |

## Demo scenarios
First upload the sample doc (app: Documents -> Pick & upload -> `sample_docs/hr_policy.txt`), or:
```bash
curl -F "file=@sample_docs/hr_policy.txt" http://localhost:8000/upload
```
1. **Document Q&A** - prompt: `What is our company's annual leave policy?`
```bash
curl -X POST http://localhost:8000/chat -H "Content-Type: application/json" -d '{"message":"What is our company'"'"'s annual leave policy?"}'
```
Expect: tool `search_documents`, answer (24 days, carry forward 5, ...), source chip `hr_policy.txt p.1`.

2. **Task creation** - prompt: `Create a task to review the annual leave policy tomorrow.`
```bash
curl -X POST http://localhost:8000/chat -H "Content-Type: application/json" -d '{"message":"Create a task to review the annual leave policy tomorrow."}'
curl http://localhost:8000/tasks
```
Expect steps: `get_current_datetime` -> `create_task` (via MCP), confirmation with the due date.

3. **Date/time** - prompt: `What is the current date and time?`
```bash
curl -X POST http://localhost:8000/chat -H "Content-Type: application/json" -d '{"message":"What is the current date and time?"}'
```
Expect step: `get_current_datetime` (via MCP).

(Windows cmd: use a JSON file, `-d @body.json`, to avoid quote problems.)

## Build an Android APK (EAS)
```bash
npm i -g eas-cli
eas login
cd mobile
eas build -p android --profile preview
```
Download the APK from the link EAS prints. An APK can't use plain `http://` LAN URLs reliably, so deploy the backend first (below) and set `MANUAL_BASE_URL` to its **https** URL (or an ngrok https URL) before building.

## Deploy backend on Render
1. Push the repo to GitHub.
2. Render -> New -> Blueprint -> select the repo (uses `render.yaml`, Docker build from repo root).
3. Set env var `OPENAI_API_KEY`.
4. Use `https://<service>.onrender.com` as `MANUAL_BASE_URL`.

Free tier notes: the service sleeps when idle (first request is slow) and the disk is ephemeral, so uploaded docs/tasks are lost on restart.

## Limitations / future work
- No auth, no per-user data; single shared collection.
- Scanned (image-only) PDFs aren't supported (no OCR).
- Fixed-size chunking; could use sentence/semantic chunking, hybrid (BM25 + vector) search and reranking.
- MCP server is spawned per chat request (simple, adds ~1s); a long-lived connection would be faster.
- No streaming responses or chat memory across requests.
- Ephemeral storage on Render free tier; use a persistent disk or managed vector DB (pgvector) for production.
- Tasks can be deleted in the app but not marked complete.

## Troubleshooting
| Symptom in the app | Cause / fix |
|---|---|
| "Can't reach the backend" | Backend not running, different Wi-Fi, Local Network permission off, or firewall. The card lists the exact URL and checks. |
| Upload error "OPENAI_API_KEY is not set" | Create `.env` in the repo root with your key, restart uvicorn. |
| Upload error "OpenAI rejected the API key" / "no credit left" / "rate limit" | Wrong key, no prepaid credit, or too many requests; full traceback is printed in the backend terminal. |
| Delete task says "running old code" (HTTP 404) | The backend was started before that code existed. Stop uvicorn and start it again (use `--reload`). |
| Chat locked with "Upload a document to start" | By design: upload a PDF/TXT first. |
| Red "Agent error: ..." in chat | Read the backend terminal; the full traceback is printed there. |
| Bundling error `Unable to resolve react-native/unstable-internals-do-not-use` | react-native and expo versions don't match. Run the 3 `npx expo install` commands in the Mobile setup step, then `npx expo start -c`. |
