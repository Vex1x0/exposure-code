"""Tool: create a file. Shows a preview and asks y/n before saving."""
import os

from core import behavior, permissions
from core.backups import backup_file
from tools import ToolError, ensure_newline, get_root, is_secret, read_text, safe_path, write_text
from ui import terminal


def create_file(path, content, confirm=True):
    """Write a new file (or overwrite one) after the user says yes."""
    if not permissions.can_write():
        raise ToolError("Permission mode READ: writes are blocked "
                        "(/permission ask to allow).")
    full = safe_path(path)
    if is_secret(full):
        raise ToolError(".env is protected. It cannot be written.")
    if os.path.isdir(full):
        raise ToolError(f"This is a folder, not a file: {path}")

    content = ensure_newline(content)
    exists = os.path.isfile(full)
    old = read_text(full) if exists else ""
    if exists and old.replace("\r\n", "\n") == content:
        terminal.info(f"File already has this content: {path}")
        return "No changes. The file already has this content."

    terminal.action(f"overwrite {path}" if exists else f"create {path}")
    if content or old:
        terminal.show_diff(old, content, path)
    else:
        terminal.dim("(empty file)")
    question = "Overwrite this file?" if exists else "Create this file?"
    if (confirm and behavior.confirm_write() and permissions.needs_confirm()
            and not terminal.ask_yes_no(question)):
        terminal.info("Cancelled. Nothing was written.")
        return "Cancelled by user. File was not written."

    if exists:
        backup_file(full, get_root(), kind="overwrite")
    write_text(full, content)
    terminal.ok(f"Saved: {path}" + (" (backup saved, /undo restores it)"
                                    if exists else ""))
    return f"Saved: {path}"
