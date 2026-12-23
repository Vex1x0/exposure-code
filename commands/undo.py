"""Command: /undo - restore the last backed-up file edit."""
from core import backups
from tools import get_root
from ui import terminal


def cmd_undo(arg, state):
    path = backups.undo_last(get_root())
    if path:
        terminal.ok(f"Restored last edit: {path}")
    else:
        terminal.error("Nothing to undo in this workspace.")
