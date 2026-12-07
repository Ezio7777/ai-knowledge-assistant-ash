"""Hand-written agent: Gemini function-calling loop (max 5 iterations)."""
import asyncio
import time

from google.genai import types

from .config import CHAT_MODEL, MAX_AGENT_STEPS, THINKING_LEVEL, client, retry_call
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

S = types.Schema
T = types.Type
TOOLS = types.Tool(function_declarations=[
    types.FunctionDeclaration(
        name="search_documents",
        description="Search the uploaded documents (vector DB) and return relevant passages.",
        parameters=S(type=T.OBJECT, required=["query"],
                     properties={"query": S(type=T.STRING, description="Search query")}),
    ),
    types.FunctionDeclaration(
        name="create_task",
        description="Create a task via the MCP server.",
        parameters=S(type=T.OBJECT, required=["title"], properties={
            "title": S(type=T.STRING, description="Task title"),
            "due_date": S(type=T.STRING, description="Due date, ISO format YYYY-MM-DD (optional)"),
        }),
    ),
    types.FunctionDeclaration(
        name="get_current_datetime",
        description="Get the current date and time (Asia/Kolkata) via the MCP server.",
        # no parameters: Gemini rejects an OBJECT schema with empty properties
    ),
])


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


async def run_agent(message: str):
    steps, sources = [], []
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=[TOOLS],
        # Gemini 3.x: Google recommends leaving temperature at its default
        **({} if CHAT_MODEL.startswith("gemini-3") else {"temperature": 0.2}),
        **({"thinking_config": types.ThinkingConfig(thinking_level=THINKING_LEVEL)} if THINKING_LEVEL else {}),
        # We run the loop ourselves, so turn off the SDK's automatic tool execution.
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=message)])]
    answer = None
    t_start = time.perf_counter()

    async with McpSession() as mcp:
        for n in range(1, MAX_AGENT_STEPS + 1):
            # 1) Ask the model what to do next
            t0 = time.perf_counter()
            resp = await asyncio.to_thread(retry_call, client.models.generate_content,
                                           model=CHAT_MODEL, contents=contents, config=config)
            print(f"[agent] model call {n}: {time.perf_counter() - t0:.1f}s")
            if not resp.candidates:             # blocked or empty response
                answer = "The model returned no response. Please rephrase and try again."
                break
            calls = resp.function_calls
            if not calls:                       # 2) no tool requested -> final answer
                answer = resp.text or ""
                break
            contents.append(resp.candidates[0].content)  # keep the model's tool request in history
            reply_parts = []
            for call in calls:                  # 3) run each requested tool
                args = dict(call.args or {})
                t1 = time.perf_counter()
                for_model, for_ui = await run_tool(call.name, args, mcp, sources)
                print(f"[agent] tool {call.name}: {time.perf_counter() - t1:.1f}s")
                steps.append({"tool": call.name, "args": args, "result": for_ui})
                # Gemini 3.x requires the response to carry the same id + name as the call
                reply_parts.append(types.Part(function_response=types.FunctionResponse(
                    id=call.id, name=call.name, response={"result": for_model})))
            # 4) send tool results back, then loop
            contents.append(types.Content(role="user", parts=reply_parts))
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
