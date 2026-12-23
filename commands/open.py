"""Command: /open <path> - change the workspace folder."""
from core import memory, workspace
from tools import get_root
from ui import terminal


def cmd_open(arg, state):
    path = str(arg or "").strip()
    if not path:
        terminal.info(f"Workspace: {get_root()}")
        return
    try:
        full = workspace.use_folder(path, base=get_root())
    except (ValueError, OSError) as error:
        terminal.error(str(error))
        return
    state["workspace"] = full
    memory.set_session_workspace(full)
    terminal.ok(f"Workspace: {full}")
