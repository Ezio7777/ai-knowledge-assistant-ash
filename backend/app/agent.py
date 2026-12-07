"""Hand-written agent: OpenAI function-calling loop (max 5 iterations)."""
import asyncio
import json
import time

from .config import AGENT_DEADLINE, CALL_TIMEOUT, CHAT_MODEL, MAX_AGENT_STEPS, REASONING_EFFORT, client
from .mcp_client import McpSession
from .rag import search

NOT_FOUND = "I couldn't find this in the uploaded documents"

SYSTEM_PROMPT = f"""You are an AI Knowledge Assistant.
- Use search_documents for questions about uploaded documents.
- Use create_task for task requests.
- Use get_current_datetime for date/time questions.
- For relative dates like "tomorrow", call get_current_datetime FIRST, then call create_task with the computed ISO date (YYYY-MM-DD).
- Answer document questions ONLY from the retrieved context. If the context does not contain the answer, say "{NOT_FOUND}."
- Be concise. After a tool succeeds, confirm the result to the user."""

# Tool menu sent to the model: name + what it does + which inputs it needs (JSON Schema).
TOOLS = [
    {"type": "function", "function": {
        "name": "search_documents",
        "description": "Search the uploaded documents (vector DB) and return relevant passages.",
        "parameters": {"type": "object", "required": ["query"],
                       "properties": {"query": {"type": "string", "description": "Search query"}}},
    }},
    {"type": "function", "function": {
        "name": "create_task",
        "description": "Create a task via the MCP server.",
        "parameters": {"type": "object", "required": ["title"], "properties": {
            "title": {"type": "string", "description": "Task title"},
            "due_date": {"type": "string", "description": "Due date, ISO format YYYY-MM-DD (optional)"},
        }},
    }},
    {"type": "function", "function": {
        "name": "get_current_datetime",
        "description": "Get the current date and time (Asia/Kolkata) via the MCP server.",
        "parameters": {"type": "object", "properties": {}},  # no inputs
    }},
]


async def run_tool(name: str, args: dict, mcp: McpSession, sources: list):
    """Execute one tool. Returns (result_for_model, result_for_ui)."""
    try:
        if name == "search_documents":
            hits = await asyncio.to_thread(search, args.get("query", ""))
            for h in hits:
                sources.append({"file": h["file"], "page": h["page"], "snippet": h["text"][:200]})
            if not hits:
                return {"passages": [], "note": "No documents found."}, []
            ui = [{"file": h["file"], "page": h["page"], "snippet": h["text"][:150]} for h in hits]
            return {"passages": [{"file": h["file"], "page": h["page"], "text": h["text"]}
                                 for h in hits]}, ui
        if name in ("create_task", "get_current_datetime"):
            result = await mcp.call(name, args)   # goes through the MCP server
            return result, result
        return {"error": f"Unknown tool {name}"}, {"error": f"Unknown tool {name}"}
    except Exception as e:  # let the model see the error and recover
        err = {"error": str(e)}
        return err, err


def _parse_args(raw: str) -> dict:
    """The model sends tool arguments as a JSON string; never let bad JSON crash the loop."""
    try:
        args = json.loads(raw or "{}")
        return args if isinstance(args, dict) else {}
    except json.JSONDecodeError:
        return {}


async def run_agent(message: str):
    steps, sources = [], []
    extra = {"reasoning_effort": REASONING_EFFORT} if REASONING_EFFORT else {}
    # No temperature on purpose: OpenAI reasoning models only accept their default.
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": message}]
    answer = None
    t_start = time.perf_counter()

    async with McpSession() as mcp:
        for n in range(1, MAX_AGENT_STEPS + 1):
            remaining = AGENT_DEADLINE - (time.perf_counter() - t_start)
            if remaining < 5:
                answer = "This took too long, so I stopped. Please try again."
                break
            # 1) Ask the model what to do next (one call never waits longer than CALL_TIMEOUT)
            t0 = time.perf_counter()
            resp = await asyncio.to_thread(
                client.chat.completions.create,
                model=CHAT_MODEL, messages=messages, tools=TOOLS,
                timeout=min(CALL_TIMEOUT, remaining), **extra)
            print(f"[agent] model call {n}: {time.perf_counter() - t0:.1f}s")
            if not resp.choices:                # blocked or empty response
                answer = "The model returned no response. Please rephrase and try again."
                break
            msg = resp.choices[0].message
            calls = msg.tool_calls or []
            if not calls:                       # 2) no tool requested -> final answer
                answer = msg.content or getattr(msg, "refusal", None) or ""
                break
            # keep the model's tool request in the history (every tool result must answer one of these ids)
            messages.append({
                "role": "assistant", "content": msg.content,
                "tool_calls": [{"id": c.id, "type": "function",
                                "function": {"name": c.function.name, "arguments": c.function.arguments}}
                               for c in calls]})
            for call in calls:                  # 3) run each requested tool
                args = _parse_args(call.function.arguments)
                t1 = time.perf_counter()
                for_model, for_ui = await run_tool(call.function.name, args, mcp, sources)
                print(f"[agent] tool {call.function.name}: {time.perf_counter() - t1:.1f}s")
                steps.append({"tool": call.function.name, "args": args, "result": for_ui})
                # 4) send the tool result back (role "tool", same id as the request), then loop
                messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(for_model)})
        if answer is None:
            answer = "I stopped after reaching the maximum number of steps."

    print(f"[agent] total: {time.perf_counter() - t_start:.1f}s, steps: {len(steps)}")
    if NOT_FOUND.lower() in answer.lower().replace("’", "'"):
        sources = []
    unique, seen = [], set()
    for s in sources:                           # de-duplicate file+page
        if (s["file"], s["page"]) not in seen:
            seen.add((s["file"], s["page"]))
            unique.append(s)
    return {"answer": answer, "sources": unique, "steps": steps}
