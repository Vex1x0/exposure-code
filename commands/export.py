"""Commands: /export and /import for session transcripts."""
from core import session_export
from tools import ToolError
from ui import terminal


def cmd_export(arg, state):
    parts = str(arg or "").split(maxsplit=2)
    number = None
    fmt = "md"
    path = None
    idx = 0
    if parts and parts[0].isdigit():
        number = int(parts[0])
        idx = 1
    if len(parts) > idx and parts[idx].lower().strip(".") in (
            "md", "markdown", "json"):
        fmt = parts[idx].lower().strip(".")
        idx += 1
    if len(parts) > idx:
        path = parts[idx].strip().strip("\"'")
    try:
        full = session_export.export_session(number, path, fmt)
    except ToolError as error:
        terminal.error(str(error))
        return
    terminal.ok("Exported: " + full)


def cmd_import(arg, state):
    path = str(arg or "").strip().strip("\"'")
    if not path:
        terminal.error("Usage: /import <session.md|session.json>")
        return
    try:
        session = session_export.import_session(path)
    except ToolError as error:
        terminal.error(str(error))
        return
    terminal.ok(f"Imported: {session['name']} "
                f"({len(session['messages'])} messages)")
    terminal.dim("Use /sessions then /switch <number> to open it.")


__all__ = ["cmd_export", "cmd_import"]
