"""/mcp: list MCP servers and tools, reload, or call a tool by hand."""
import json

from core import log_error, mcp
from ui import terminal

MAX_SHOWN = 4000


def _show_servers(config):
    rows = mcp.status(config)
    if not rows:
        terminal.dim("No MCP servers in config.json (mcp.servers).")
        return
    any_ok = False
    for row in rows:
        if row["ok"]:
            any_ok = True
            terminal.ok(f"{row['name']} ({len(row['tools'])} tools)")
            for name in row["tools"]:
                terminal.raw(f"  {row['name']}.{name}")
        else:
            terminal.warn(f"{row['name']} unavailable: {row['error']}")
    if any_ok:
        terminal.dim("The AI calls these tools by itself when you describe "
                     "the task. /mcp call is only for manual use.")


def cmd_mcp(arg, state):
    config = state.get("config") or {}
    parts = (arg or "").strip().split(maxsplit=1)
    sub = parts[0].lower() if parts else ""
    rest = parts[1].strip() if len(parts) > 1 else ""

    if sub in ("connect", "start", "reload", "restart"):
        errors = mcp.reload(config)
        if errors:
            for name, message in errors.items():
                terminal.warn(f"{name} unavailable: {message}")
        else:
            terminal.ok("MCP servers connected.")
        _show_servers(config)
        return

    if sub == "call":
        name, _, raw = rest.partition(" ")
        name = name.strip()
        if not name:
            terminal.error("Use: /mcp call server.tool {\"arg\": \"value\"}")
            return
        raw = raw.strip() or "{}"
        try:
            arguments = json.loads(raw)
        except ValueError as error:
            terminal.error(f"Arguments are not valid JSON: {error}")
            return
        if not isinstance(arguments, dict):
            terminal.error('Arguments must be one JSON object, like {"path": "a.txt"}')
            return
        try:
            result = mcp.call_tool(name, arguments, config)
        except mcp.MCPError as error:
            log_error(f"/mcp call {name}", error)
            terminal.error(str(error))
            return
        terminal.action(f"mcp {name}")
        text = str(result or "")
        if len(text) > MAX_SHOWN:
            text = text[:MAX_SHOWN] + "\n... (output cut)"
        if text.strip():
            terminal.raw(text.rstrip())
        else:
            terminal.dim("(empty result)")
        return

    if sub in ("", "list", "tools", "status"):
        _show_servers(config)
        return

    terminal.error(f"Unknown /mcp option: {sub}. Use /mcp, /mcp connect, "
                   "/mcp call server.tool {\"arg\": 1}")
