"""Command: /mcp - discovery and status only (no AI tool calls)."""
from core import mcp
from ui import terminal


def cmd_mcp(arg, state):
    parts = str(arg or "").strip().split(maxsplit=1)
    action = parts[0].lower() if parts else ""
    rest = parts[1].strip() if len(parts) > 1 else ""
    try:
        if action in ("reload", "restart", "reset"):
            mcp.reset()
            terminal.ok("MCP servers reset.")
        elif action == "stop":
            if rest:
                if mcp.stop_one(rest):
                    terminal.ok(f"MCP stopped: {rest}")
                else:
                    terminal.warn(f"MCP server not running: {rest}")
            else:
                mcp.stop_all()
                terminal.ok("MCP servers stopped.")
        elif action in ("enable", "disable"):
            terminal.ok("MCP " + mcp.set_enabled(rest, action == "enable"))
        elif action == "tools":
            if not rest:
                terminal.error("Usage: /mcp tools <name>")
                return
            tools = mcp.tools_for(rest)
            if not tools:
                terminal.dim(f"No tools discovered for {rest}.")
            else:
                terminal.raw(f"Tools of {rest} ({len(tools)}):")
                for tool in tools:
                    terminal.raw(f"  - {tool}")
        elif action and action not in ("status",):
            terminal.error(
                "Usage: /mcp [status | reload | stop [name] | "
                "enable <name> | disable <name> | tools <name>]")
            return
    except mcp.MCPError as error:
        terminal.error(str(error))
        return
    for line in mcp.status_lines():
        terminal.raw(line)
