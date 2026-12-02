"""MCP server (FastMCP, stdio). Tools: create_task, get_current_datetime.
IMPORTANT: never print() to stdout here - stdout is the MCP protocol channel."""
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

try:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP
except ImportError:  # mcp 2.x renamed FastMCP -> MCPServer
    try:
        from mcp.server.mcpserver import MCPServer as FastMCP
    except ImportError:
        from mcp.server import MCPServer as FastMCP

mcp = FastMCP("ai-knowledge-assistant")

DB_PATH = Path(os.getenv("TASKS_DB", Path(__file__).resolve().parent.parent / "data" / "tasks.db"))
TZ = ZoneInfo("Asia/Kolkata")


def _conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""CREATE TABLE IF NOT EXISTS tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        due_date TEXT,
        created_at TEXT NOT NULL)""")
    return conn


@mcp.tool()
def create_task(title: str, due_date: str | None = None) -> str:
    """Create a task. due_date is optional, ISO format (YYYY-MM-DD)."""
    created_at = datetime.now(TZ).isoformat(timespec="seconds")
    conn = _conn()
    try:
        cur = conn.execute("INSERT INTO tasks (title, due_date, created_at) VALUES (?, ?, ?)",
                           (title, due_date, created_at))
        conn.commit()
        task = {"id": cur.lastrowid, "title": title, "due_date": due_date, "created_at": created_at}
    finally:
        conn.close()
    return json.dumps(task)


@mcp.tool()
def get_current_datetime() -> str:
    """Current date and time in Asia/Kolkata (ISO + human readable)."""
    now = datetime.now(TZ)
    return json.dumps({
        "iso": now.isoformat(timespec="seconds"),
        "human": now.strftime("%A, %d %B %Y, %I:%M %p IST"),
        "timezone": "Asia/Kolkata",
    })


if __name__ == "__main__":
    mcp.run(transport="stdio")
