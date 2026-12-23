"""Commands: /read and /list"""
from tools import get_root
from tools.list_folder import list_folder
from tools.read_file import read_file
from ui import terminal
from ui.colors import GRAY, paint


def clean(arg):
    """Remove spaces and quotes around a path."""
    return arg.strip().strip("\"'")


def cmd_read(arg, state):
    path = clean(arg)
    if not path:
        terminal.error("Usage: /read <file>")
        return
    text = read_file(path)
    terminal.info(f"--- {path} ---")
    for number, line in enumerate(text.splitlines(), 1):
        terminal.raw(paint(f"{number:4} ", GRAY) + line)


def cmd_list(arg, state):
    path = clean(arg) or "."
    terminal.info(f"Workspace: {get_root()}")
    terminal.info(list_folder(path, depth=4))
