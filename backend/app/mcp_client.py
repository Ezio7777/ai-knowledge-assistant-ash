"""MCP client: spawns mcp_server/server.py over stdio and calls its tools."""
import json
import os
import sys
import tempfile
from contextlib import AsyncExitStack

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from .config import MCP_SERVER_PATH, TASKS_DB


class McpSession:
    """Use as `async with McpSession() as mcp:`. The server process starts lazily
    on the first tool call and is shut down when the block ends."""

    def __init__(self):
        self.stack = AsyncExitStack()
        self.session = None
        self.dead = None                                 # message if the server failed to start/died
        self.errlog = tempfile.TemporaryFile(mode="w+")  # the server's stderr is written here

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        try:
            await self.stack.aclose()  # closes session + kills the server process
        except Exception:
            pass  # the server may already be dead
        finally:
            self.errlog.close()

    def _explain(self, e: Exception) -> str:
        """Turn 'Connection closed' into the server's real error (its last stderr lines)."""
        try:
            self.errlog.flush()
            self.errlog.seek(0)
            out = self.errlog.read()[-800:].strip()
        except Exception:
            out = ""
        if out:
            print("MCP server stderr:\n" + out, file=sys.stderr)
            return f"MCP server failed ({e}). Server output: {out}"
        return f"MCP call failed: {e}"

    async def _start(self):
        params = StdioServerParameters(
            command=sys.executable,                 # same Python that runs the backend
            args=[str(MCP_SERVER_PATH)],
            env={**os.environ, "TASKS_DB": str(TASKS_DB)},  # same DB the /tasks endpoint reads
        )
        read, write = await self.stack.enter_async_context(stdio_client(params, errlog=self.errlog))
        self.session = await self.stack.enter_async_context(ClientSession(read, write))
        await self.session.initialize()  # MCP handshake

    async def _run(self, fn):
        """Start the server if needed, run fn(session); on failure remember why."""
        if self.dead:
            raise RuntimeError(self.dead)
        try:
            if self.session is None:
                await self._start()
            return await fn(self.session)
        except Exception as e:
            self.dead = self._explain(e)
            raise RuntimeError(self.dead) from e

    async def list_tools(self):
        res = await self._run(lambda s: s.list_tools())
        return [t.name for t in res.tools]

    async def call(self, name: str, args: dict):
        result = await self._run(lambda s: s.call_tool(name, args))
        text = "".join(c.text for c in result.content if getattr(c, "type", "") == "text")
        if getattr(result, "isError", getattr(result, "is_error", False)):
            raise RuntimeError(text or "MCP tool error")
        try:
            return json.loads(text)  # our tools return JSON strings
        except json.JSONDecodeError:
            return {"text": text}
