"""MCP client: spawns mcp_server/server.py over stdio and calls its tools."""
import json
import os
import sys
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

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        await self.stack.aclose()  # closes session + kills the server process

    async def _start(self):
        params = StdioServerParameters(
            command=sys.executable,                 # same Python that runs the backend
            args=[str(MCP_SERVER_PATH)],
            env={**os.environ, "TASKS_DB": str(TASKS_DB)},  # same DB the /tasks endpoint reads
        )
        read, write = await self.stack.enter_async_context(stdio_client(params))
        self.session = await self.stack.enter_async_context(ClientSession(read, write))
        await self.session.initialize()  # MCP handshake

    async def call(self, name: str, args: dict):
        if self.session is None:
            await self._start()
        result = await self.session.call_tool(name, args)
        text = "".join(c.text for c in result.content if getattr(c, "type", "") == "text")
        if result.isError:
            raise RuntimeError(text or "MCP tool error")
        try:
            return json.loads(text)  # our tools return JSON strings
        except json.JSONDecodeError:
            return {"text": text}
