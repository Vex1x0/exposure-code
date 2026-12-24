"""Tool: edit a file. Shows a diff and asks y/n before saving."""
import os

from core import behavior, permissions
from core.backups import backup_file
from tools import ToolError, ensure_newline, get_root, is_secret, read_text, safe_path, write_text
from ui import terminal


def edit_file(path, new_content, confirm=True):
    """Replace a file with new content after the user says yes."""
    if not permissions.can_write():
        raise ToolError("Permission mode READ: edits are blocked "
                        "(/permission ask to allow).")
    full = safe_path(path)  # only inside the workspace
    if is_secret(full):
        raise ToolError(".env is protected. It cannot be edited.")
    if not os.path.isfile(full):
        raise ToolError(f"File not found: {path} (use CREATE for a new file)")
    if not new_content.strip():
        raise ToolError("The new content is empty. Edit cancelled.")

    old = read_text(full)
    new = ensure_newline(new_content).replace("\r\n", "\n")
    if old.replace("\r\n", "\n") == new:
        terminal.info(f"No changes needed: {path}")
        return "No changes. The file already has this content."

    terminal.action(f"edit {path}")
    terminal.show_diff(old, new, path)
    if (confirm and behavior.confirm_write() and permissions.needs_confirm()
            and not terminal.ask_yes_no("Save this change?")):
        terminal.info("Cancelled. File not changed.")
        return "Cancelled by user. File was not changed."

    if "\r\n" in old:
        new = new.replace("\n", "\r\n")  # keep Windows line endings
    backup = backup_file(full, get_root())
    write_text(full, new)
    if backup:
        terminal.ok(f"Saved: {path} (backup saved, /undo restores it)")
    else:
        terminal.ok(f"Saved: {path}")
    return f"Saved: {path}"
