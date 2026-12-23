"""Tool: list files and folders."""
import os

from tools import IGNORE_DIRS, ToolError, is_secret, safe_path

MAX_LINES = 200


def list_folder(path=".", depth=2):
    """Return a short tree of a folder (2 levels deep)."""
    full = safe_path(path)
    if not os.path.isdir(full):
        raise ToolError(f"Folder not found: {path}")
    lines = []
    _walk(full, 0, depth, lines)
    if not lines:
        return "(empty folder)"
    if len(lines) >= MAX_LINES:
        lines.append("... (list cut)")
    return "\n".join(lines)


def _walk(folder, level, depth, lines):
    """Add the entries of one folder (folders first)."""
    try:
        names = sorted(os.listdir(folder), key=lambda n: (
            not os.path.isdir(os.path.join(folder, n)), n.lower()))
    except OSError:
        return
    for name in names:
        if len(lines) >= MAX_LINES:
            return
        full = os.path.join(folder, name)
        if os.path.isdir(full):
            if name in IGNORE_DIRS:
                continue
            lines.append("  " * level + name + "/")
            if level + 1 < depth:
                _walk(full, level + 1, depth, lines)
        elif not is_secret(name):
            lines.append("  " * level + name)
