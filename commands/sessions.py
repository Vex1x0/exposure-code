"""Session commands: /new, /sessions, /switch, /rename and /delete."""
import os

from core import memory
from tools import get_root, set_root
from ui import banner, menu, terminal


def _parse_number(arg, command):
    value = str(arg or "").strip()
    if not value.isdigit() or int(value) < 1:
        terminal.error(f"Usage: {command} <number>")
        return None
    return int(value)


def _apply_session_workspace(session, state):
    """A switched session brings its saved workspace folder back."""
    path = (session or {}).get("workspace")
    if path and os.path.isdir(path):
        set_root(path)
        state["workspace"] = path
        return path
    state["workspace"] = get_root()
    memory.set_session_workspace(get_root())
    return None


def cmd_new(arg, state):
    name = " ".join(str(arg or "").split()) or None
    session = memory.new_session(name, workspace=get_root())
    state["history"] = memory.load_history()
    banner.show_banner(state["config"], get_root())
    terminal.ok(f"New session: {session['name']}")


def cmd_sessions(arg, state):
    sessions = memory.list_sessions()
    if not sessions:
        terminal.warn("No sessions yet. Use /new to start one.")
        return
    terminal.raw()
    terminal.raw(menu.session_table(sessions, memory.session_name()))


def cmd_switch(arg, state):
    number = _parse_number(arg, "/switch")
    if number is None:
        return
    session = memory.switch_session(number)
    if session is None:
        terminal.error("No session with that number. Use /sessions")
        return
    state["history"] = memory.load_history()
    _apply_session_workspace(session, state)
    banner.show_banner(state["config"], get_root())
    terminal.ok(f"Switched to: {session['name']}")


def cmd_rename(arg, state):
    name = memory.rename_session(arg)
    if name is None:
        terminal.error("Usage: /rename <name>")
        return
    banner.show_banner(state["config"], get_root())
    terminal.ok(f"Session renamed to: {name}")


def cmd_delete(arg, state):
    number = _parse_number(arg, "/delete")
    if number is None:
        return
    sessions = memory.list_sessions()
    if not 1 <= number <= len(sessions):
        terminal.error("No session with that number. Use /sessions")
        return
    name = sessions[number - 1]["name"]
    if not terminal.ask_yes_no(f"Delete session '{name}'?"):
        terminal.dim("Delete cancelled.")
        return
    if memory.delete_session(number) is None:
        terminal.error("Could not delete that session.")
        return
    state["history"] = memory.load_history()
    _apply_session_workspace(memory.active_session(), state)
    banner.show_banner(state["config"], get_root())
    terminal.ok(f"Deleted: {name}")
