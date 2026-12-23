"""Shared helpers for all tools. The project folder (root) is set once at start."""
import os
from typing import Iterator, Optional


class ToolError(Exception):
    """A normal tool problem (file missing, bad path). It is shown to the user."""


IGNORE_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv",
               ".idea", ".vscode", "dist", "build"}
MAX_FILE_BYTES = 1_000_000

_root = os.getcwd()


def set_root(path: str) -> None:
    """Set the project folder."""
    global _root
    _root = os.path.realpath(path)


def get_root() -> str:
    """Return the project folder."""
    return _root


def resolve_path(path: str, base: Optional[str] = None) -> str:
    """Full path without the workspace check (used for outside warnings)."""
    raw = str(path or ".").strip().strip("\"'")
    raw = os.path.expandvars(os.path.expanduser(raw))
    root = base or _root
    if not os.path.isabs(raw):
        raw = os.path.join(root, raw)
    return os.path.realpath(os.path.abspath(raw))


def is_inside(path: str, root: Optional[str] = None) -> bool:
    """True when path is the workspace folder or below it."""
    root_n = os.path.normcase(os.path.realpath(root or _root))
    full_n = os.path.normcase(os.path.realpath(path))
    return full_n == root_n or full_n.startswith(root_n + os.sep)


def safe_path(path: str) -> str:
    """Make a full path. Block anything outside the project folder."""
    full = resolve_path(path)
    if not is_inside(full):
        raise ToolError(f"Path is outside the project folder: {path}")
    return full


def is_secret(path: str) -> bool:
    """True for .env files. They are never read by the AI."""
    name = os.path.basename(path).lower()
    return name == ".env" or name.startswith(".env.")


def walk_files(limit: int = 2000) -> Iterator[str]:
    """Yield project file paths (relative, with / slashes)."""
    count = 0
    for folder, dirs, names in os.walk(_root):
        dirs[:] = sorted(d for d in dirs if d not in IGNORE_DIRS)
        for name in sorted(names):
            if is_secret(name):
                continue
            full = os.path.join(folder, name)
            yield os.path.relpath(full, _root).replace("\\", "/")
            count += 1
            if count >= limit:
                return


def read_text(full: str) -> str:
    """Read a UTF-8 text file. Raises ToolError for big or binary files."""
    if os.path.getsize(full) > MAX_FILE_BYTES:
        raise ToolError("File is too big (over 1 MB).")
    with open(full, "rb") as f:
        raw = f.read()
    if b"\0" in raw:
        raise ToolError("This looks like a binary file, not text.")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ToolError("File is not UTF-8 text.")


def write_text(full: str, text: str) -> None:
    """Write a UTF-8 text file. Makes the folders if needed."""
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "wb") as f:
        f.write(text.encode("utf-8"))


def ensure_newline(text: str) -> str:
    """Make sure the text ends with a new line."""
    if text == "" or text.endswith("\n"):
        return text
    return text + "\n"
