"""Tool: delete a file. Always asks y/n first."""
import os

from core import behavior
from core.backups import backup_file
from tools import ToolError, get_root, is_secret, safe_path
from ui import terminal


def delete_file(path):
    """Delete one file after the user says yes."""
    full = safe_path(path)  # only inside the workspace
    if is_secret(full):
        raise ToolError(".env is protected. It cannot be deleted.")
    if not os.path.exists(full):
        raise ToolError(f"File not found: {path}")
    if not os.path.isfile(full):
        raise ToolError("Only files can be deleted, not folders.")

    terminal.action(f"delete {path}")
    terminal.warn(f"This will permanently delete: {path}")
    if behavior.confirm_write() and not terminal.ask_yes_no("Delete this file?"):
        terminal.info("Cancelled. File kept.")
        return "Cancelled by user. File was not deleted."

    backup = backup_file(full, get_root(), kind="delete")
    os.remove(full)
    if backup:
        terminal.ok(f"Deleted: {path} (backup saved, /undo restores it)")
    else:
        terminal.ok(f"Deleted: {path}")
    return f"Deleted: {path}"
