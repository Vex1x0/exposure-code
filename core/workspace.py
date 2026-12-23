"""Workspace folder switching and the recent folder list.

Config, .env, memory and sessions always stay in the exposure-code folder.
Only the tools root (the folder the AI may work in) changes here.
"""
import json
import os

from core import BASE_DIR, log_error

RECENT_FILE = os.path.join(BASE_DIR, "memory", "recent_folders.json")
MAX_RECENT = 10


def normalize(path, base=None):
    """Make a full folder path. Relative paths start at base (workspace)."""
    raw = str(path or "").strip().strip("\"'")
    if not raw:
        return ""
    raw = os.path.expandvars(os.path.expanduser(raw))
    if not os.path.isabs(raw):
        raw = os.path.join(base or os.getcwd(), raw)
    return os.path.realpath(os.path.abspath(raw))


def ensure_folder(path, base=None, create=True):
    """Return a full folder path. Makes the folder when create is True."""
    full = normalize(path, base)
    if not full:
        raise ValueError("Empty folder path.")
    if os.path.isfile(full):
        raise ValueError(f"Not a folder: {full}")
    if not os.path.isdir(full):
        if not create:
            raise ValueError(f"Folder not found: {full}")
        os.makedirs(full, exist_ok=True)
    return full


def load_recent():
    """Return recent folders, newest first, that still exist."""
    try:
        with open(RECENT_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return []
    except Exception as error:
        log_error("read recent folders", error)
        return []
    if not isinstance(data, list):
        return []
    items = []
    for path in data:
        if isinstance(path, str) and os.path.isdir(path) \
                and path not in items:
            items.append(path)
    return items


def save_recent(items):
    try:
        os.makedirs(os.path.dirname(RECENT_FILE), exist_ok=True)
        with open(RECENT_FILE, "w", encoding="utf-8") as f:
            json.dump(items[:MAX_RECENT], f, indent=2, ensure_ascii=False)
            f.write("\n")
    except Exception as error:
        log_error("save recent folders", error)


def add_recent(path):
    """Put a folder at the top of the recent list."""
    full = os.path.realpath(str(path))
    items = [p for p in load_recent()
             if os.path.normcase(p) != os.path.normcase(full)]
    items.insert(0, full)
    save_recent(items)
    return items[:MAX_RECENT]


def use_folder(path, base=None, create=True):
    """Switch the tools workspace and remember the folder. Returns full path."""
    full = ensure_folder(path, base, create)
    from tools import set_root
    set_root(full)
    add_recent(full)
    return full
