"""Command: /mcp - show MCP servers and their tools."""
from core import mcp
from ui import terminal


def cmd_mcp(arg, state):
    action = str(arg or "").strip().lower()
    if action in ("reload", "restart", "reset"):
        mcp.reset()
        terminal.ok("MCP servers reset.")
    elif action == "stop":
        mcp.stop_all()
        terminal.ok("MCP servers stopped.")
    for line in mcp.status_lines():
        terminal.raw(line)
