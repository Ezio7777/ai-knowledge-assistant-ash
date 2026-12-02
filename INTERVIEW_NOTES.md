# Interview Notes

## (a) 2-minute architecture walkthrough (script)
"AI Knowledge Assistant is an Expo React Native app talking to a FastAPI backend. It has two flows.

**Ingestion:** the user uploads a PDF or TXT. The backend extracts text page by page with pypdf, splits it into 800-character chunks with 150 overlap, embeds each chunk with the configured Gemini embedding model (`gemini-embedding-2`; the document/query task is written as a text prefix, older models use RETRIEVAL_DOCUMENT/RETRIEVAL_QUERY task types), and stores vectors plus metadata (file, page, chunk index) in ChromaDB with cosine distance.

**Chat:** each message goes to my agent, a hand-written loop around Gemini function calling, capped at 5 iterations. The model sees three tools: `search_documents`, `create_task`, `get_current_datetime`. At each step it either answers or requests a tool. `search_documents` embeds the question with RETRIEVAL_QUERY and pulls the top 4 chunks from Chroma. The other two tools run through MCP: my backend is an MCP client that spawns `mcp_server/server.py` over stdio; that FastMCP server writes tasks to SQLite and returns the Kolkata time. Tool results go back to the model, which writes the final answer.

The system prompt forces answers only from retrieved context, so no context means 'I couldn't find this in the uploaded documents'. The API returns the answer, sources (file + page) and every tool step, and the app shows source chips and a collapsible tool-execution card. No LangChain: I wanted to show I understand the loop itself."

## (b) 25 likely questions

1. **What is an LLM?** A neural network (transformer) trained to predict the next token; at scale it can follow instructions, summarise and reason. It has no access to my private data unless I put it in the prompt.
2. **What is an embedding?** A fixed-length vector (about 3072 floats by default for Gemini embedding models) representing meaning; similar texts land close together.
3. **What is cosine similarity?** The cosine of the angle between two vectors: 1 = same direction, 0 = unrelated. It ignores vector length, so it compares meaning rather than text size. Chroma returns cosine *distance* = 1 - similarity.
4. **Why different task types (RETRIEVAL_DOCUMENT / RETRIEVAL_QUERY)?** The model is trained so questions and the passages that answer them end up near each other; the asymmetric task types improve retrieval quality. gemini-embedding-2 has no task_type parameter, so I put the task in the text (`task: search result | query: ...` and `title: ... | text: ...`).
5. **Chunk size tradeoffs?** Small chunks: precise matches but lose context. Large chunks: more context but diluted embeddings and more prompt tokens. 800 chars (~150-200 words) is a decent middle for policy text.
6. **Why overlap?** A sentence cut at a chunk boundary would be split in two; 150 chars of overlap keeps boundary content intact in at least one chunk.
7. **RAG vs fine-tuning?** RAG injects fresh, private facts at query time, is cheap, updatable (delete/re-upload) and gives citations. Fine-tuning changes behaviour/style, is costly, goes stale and can't cite. For knowledge, use RAG.
8. **How do you control hallucination?** System prompt restricts to retrieved context with a fixed fallback sentence, default temperature on Gemini 3 (Google recommends not changing it; 0.2 is used on 2.x models), top-k limited context, citations shown so users can verify, and sources hidden when the answer is "not found". Not bulletproof; would add evals and relevance-score thresholds.
9. **What is a vector database?** A store optimised for nearest-neighbour search over vectors (HNSW index in Chroma), plus metadata filtering.
10. **Chroma vs pgvector?** Chroma: zero setup, embedded, great for prototypes. pgvector: vectors inside Postgres next to relational data, with transactions, joins, backups, SQL filters; better for production when Postgres is already there.
11. **What is an AI agent?** An LLM in a loop that can choose actions (tools), observe results and continue until it can answer.
12. **Agent loop vs LangGraph?** My loop is ~30 lines and fully transparent, ideal for 3 tools. LangGraph adds explicit state machines, branching, persistence, human-in-the-loop and retries; worth it for complex multi-step or multi-agent workflows.
13. **What is function calling?** I send tool schemas (name, description, JSON-schema params). The model returns a structured call (name + args) instead of text. *My code* executes it and sends the result back; the model never runs anything itself.
14. **Why `automatic_function_calling` disabled?** The SDK can auto-execute Python functions; I disabled it to run and log the loop myself and to route calls through MCP.
15. **What is MCP?** Model Context Protocol: an open standard for exposing tools/resources/prompts to AI apps through a client-server protocol (JSON-RPC), so any MCP client can use any MCP server without custom glue.
16. **Why stdio transport?** The client spawns the server as a child process and talks over stdin/stdout: no ports, no network, no auth, simplest and secure for local tools. HTTP-based transports are for remote/shared servers. (Hence: never `print()` in the server.)
17. **Why is MCP better than direct function calls here?** Tools become reusable and swappable: the same server works in Claude Desktop or another agent, and tool code is isolated in its own process.
18. **How does "tomorrow" work?** The model can't know today's date. The prompt forces `get_current_datetime` first; the model computes tomorrow's ISO date and passes it to `create_task`.
19. **What happens on 429/503?** `retry_call` waits 1s, 2s, 4s... (exponential backoff) up to 5 tries, then raises; the API returns a clear 502 message.
20. **How do you prevent infinite loops?** `MAX_AGENT_STEPS = 5`; after that the user gets a fallback message.
21. **Security concerns?** No auth; open CORS; file name sanitised with `os.path.basename`; only pdf/txt accepted; prompt injection inside uploaded documents is possible (document text could try to instruct the model). Mitigations: auth, upload size limits, per-user collections, treating retrieved text as data, tool allow-lists/confirmation for write actions.
22. **How would you scale it?** Move to a managed vector DB or pgvector, run ingestion as background jobs (queue), keep a persistent MCP connection, cache embeddings, add rate limits, per-user namespaces, stream responses, use async Gemini client.
23. **How would you improve retrieval quality?** Hybrid BM25 + vector search, reranker, semantic/sentence-aware chunking, metadata filters, query rewriting, score thresholds, evaluation set (recall@k).
24. **Why Gemini?** Free tier, good function calling, one API for chat and embeddings. Model names come from `.env` (`LLM_MODEL`, `EMBED_MODEL`); the Chroma collection name includes the embedding model so vectors from different models are never mixed.
25. **What would you do differently with more time?** Auth + multi-user, tests/evals, streaming, OCR for scanned PDFs, persistent storage, task management UI, conversation memory.

## (c) Line-by-line: the 5 key functions

### 1. `run_agent` (backend/app/agent.py), the agent loop
```python
config = types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, tools=[TOOLS], temperature=0.2,
    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
```
Model settings: rules (system prompt), the 3 tool schemas, default temperature on Gemini 3 models (0.2 on older ones), and SDK auto tool execution turned off because I run the loop.
```python
contents = [types.Content(role="user", parts=[types.Part.from_text(text=message)])]
```
The conversation history sent to the model; starts with just the user's message.
```python
async with McpSession() as mcp:
    for _ in range(MAX_AGENT_STEPS):
```
Opens the MCP wrapper (server starts lazily, closes at the end). The `for` is the 5-iteration safety cap.
```python
resp = await asyncio.to_thread(retry_call, client.models.generate_content, model=CHAT_MODEL, contents=contents, config=config)
```
Ask the model what to do next. The SDK call is blocking, so it runs in a thread to keep FastAPI responsive; `retry_call` adds backoff.
```python
calls = resp.function_calls
if not calls:
    answer = resp.text or ""
    break
```
No tool requested means the model is done: take the text as the final answer and leave the loop.
```python
contents.append(resp.candidates[0].content)
```
Add the model's own tool request to history (the next call must see what it asked for).
```python
for call in calls:
    args = dict(call.args or {})
    for_model, for_ui = await run_tool(call.name, args, mcp, sources)
    steps.append({"tool": call.name, "args": args, "result": for_ui})
    reply_parts.append(types.Part(function_response=types.FunctionResponse(id=call.id, name=call.name, response={"result": for_model})))
```
For each requested tool: run it, record a step for the mobile tool card, and wrap the result as a function-response part.
```python
contents.append(types.Content(role="user", parts=reply_parts))
```
Feed tool results back; the loop repeats so the model can answer or call another tool.
After the loop: if the answer is the "couldn't find" sentence, sources are cleared; duplicate file+page sources are removed.

### 2. `chunk_text` (rag.py)
```python
text = " ".join(text.split())
```
Collapse all whitespace/newlines into single spaces.
```python
chunks, step = [], size - overlap
```
Window advances 650 chars (800 - 150), so neighbours share 150 chars.
```python
for start in range(0, len(text), step):
    piece = text[start:start + size].strip()
    if piece: chunks.append(piece)
```
Cut each 800-char window; skip empty pieces.
```python
    if start + size >= len(text): break
```
Stop once a window has reached the end, to avoid a tiny duplicate trailing chunk.

### 3. `search` (rag.py)
```python
if collection.count() == 0: return []
```
Nothing indexed yet.
```python
qvec = embed([query], "RETRIEVAL_QUERY")[0]
```
Turn the question into a vector using the query task type.
```python
res = collection.query(query_embeddings=[qvec], n_results=min(k, collection.count()), include=[...])
```
Chroma finds the nearest vectors by cosine distance. `min` avoids asking for more results than exist.
```python
"score": round(1 - dist, 3)
```
Convert cosine distance back to similarity. Returns text + file + page for the model and the UI.

### 4. `retry_call` (config.py)
```python
for attempt in range(max_tries):
    try: return fn(*args, **kwargs)
```
Try the call; if it works, return immediately.
```python
except genai_errors.APIError as e:
    retryable = getattr(e, "code", None) in (429, 503)
    if not retryable or attempt == max_tries - 1: raise
```
Only rate-limit (429) or overload (503) errors are retried; anything else, or the last attempt, is raised.
```python
time.sleep(delay); delay *= 2
```
Wait 1s, 2s, 4s, 8s: exponential backoff gives the API time to recover.

### 5. `McpSession.call` + server `create_task` (mcp_client.py / server.py)
```python
if self.session is None: await self._start()
```
First tool call spawns the server: `stdio_client` runs `python mcp_server/server.py` as a child process; `ClientSession.initialize()` performs the MCP handshake.
```python
result = await self.session.call_tool(name, args)
text = "".join(c.text for c in result.content if getattr(c, "type", "") == "text")
```
Send a JSON-RPC `tools/call`; MCP returns content blocks; I join the text blocks.
```python
if result.isError: raise RuntimeError(...)
return json.loads(text)
```
Surface tool errors; our tools return JSON strings so I parse them into dicts.
Server side:
```python
@mcp.tool()
def create_task(title: str, due_date: str | None = None) -> str:
```
The decorator registers the function as an MCP tool; the type hints + docstring become its schema/description.
```python
cur = conn.execute("INSERT INTO tasks (title, due_date, created_at) VALUES (?, ?, ?)", (title, due_date, created_at))
```
Parameterised insert (safe from SQL injection); `cur.lastrowid` gives the new id, returned as JSON.

## (d) 3-minute live demo script
1. (20s) Show the repo layout and say the four pieces: app, FastAPI, RAG/Chroma, MCP server. Show `/health` in the browser.
2. (30s) **Documents tab:** upload `hr_policy.txt`; point out "N chunks indexed" (extraction -> chunking -> embeddings -> Chroma).
3. (50s) **Scenario 1:** tap "What is our company's annual leave policy?" Show answer, the `hr_policy.txt p.1` chip, then expand the steps card: `search_documents`, retrieved passages. Say: "answers only from retrieved context."
4. (60s) **Scenario 2:** "Create a task to review the annual leave policy tomorrow." Expand the card: first `get_current_datetime` (MCP), then `create_task` with the computed date (MCP). Switch to Documents tab -> Tasks -> Refresh to show the SQLite row.
5. (20s) **Scenario 3:** "What is the current date and time?" -> one MCP tool card.
6. (20s) Ask something not in the doc ("What is the CEO's salary?") -> "I couldn't find this in the uploaded documents." (hallucination control). Close with limitations and next steps.

Backup if Wi-Fi fails: run the three `curl` commands from the README in a terminal.

## (e) Connection to a Paris housing listing platform
- **Semantic listing search:** embed each listing (title, description, neighbourhood, amenities) and store the vector in Postgres with **pgvector**. A user query like "quiet 2-bedroom near a park in the 11th, good for a family" is embedded with the same model and matched by cosine similarity, which beats keyword search for descriptive intent and for French/English mixed queries.
- **Hybrid filtering in SQL:** combine vector similarity with hard filters (arrondissement, price range, surface m², furnished, DPE rating) in a single query: `WHERE price <= $1 AND arrondissement = $2 ORDER BY embedding <=> $3 LIMIT 10`. This is the main reason to choose pgvector over a separate vector DB: one database, transactional, joins with users/favourites.
- **Agentic assistant:** the same tool-calling loop could expose `search_listings`, `get_commute_time`, `save_search` or `book_viewing` as tools (some via MCP), so a user can say "find me a flat under 1,500 euros and book a viewing Saturday."
- **RAG over documents:** lease contracts, building regulations or agency FAQs can be chunked and cited the same way as the HR policy here.
- **Stack fit:** a Next.js frontend with Node API routes and Postgres works naturally: embeddings generated at listing ingest time (background job), queried through a thin Node/Python service; this project's ingest -> embed -> store -> retrieve -> cite pipeline maps over directly.
- **Production notes:** multilingual embeddings (French), re-embedding when listings change, an HNSW index in pgvector, relevance evaluation (recall@k on real queries), and GDPR-aware handling of user data.
