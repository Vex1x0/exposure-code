"""Personality modes: one Markdown file per mode in personalities/.

Add a new file (for example testmode.md) and it shows up in
Ctrl+P > Switch personality after Reload behavior. The chosen mode is saved
as "personality = <name>" in EXPOSURE.md and its text is added to the
system prompt, so the next message already uses the new tone.
"""
import os

from core import BASE_DIR, behavior, log_error

DIR = os.path.join(BASE_DIR, "personalities")


def folder():
    """The folder that holds the personality files."""
    return DIR


def files():
    """Sorted .md file names in the personalities folder."""
    try:
        return sorted(name for name in os.listdir(DIR)
                      if name.lower().endswith(".md"))
    except FileNotFoundError:
        return []
    except Exception as error:
        log_error("list personalities", error)
        return []


def names():
    """Mode names (file name without .md), in file order."""
    return [os.path.splitext(name)[0] for name in files()]


def _file_map():
    return {os.path.splitext(name)[0].lower(): name for name in files()}


def _display_name(text, stem):
    for line in text.splitlines():
        line = line.strip()
        if line.lower().startswith("name:"):
            return line.split(":", 1)[1].strip()
    return stem.replace("_", " ").title()


def get(name):
    """One personality as {key, name, text, file}, or None."""
    wanted = str(name or "").strip().lower()
    real = _file_map().get(wanted)
    if real is None:
        return None
    path = os.path.join(DIR, real)
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except Exception as error:
        log_error("read personality " + real, error)
        return None
    key = os.path.splitext(real)[0]
    return {"key": key, "name": _display_name(text, key),
            "text": text, "file": path}


def current():
    """The personality saved in EXPOSURE.md (normal when it is missing)."""
    data = get(behavior.personality_name())
    if data is not None:
        return data
    fallback = get("normal")
    if fallback is not None:
        return fallback
    return {"key": "normal", "name": "Normal", "text": "", "file": None}


def display(name):
    """Pretty name for a mode: 'teacher' -> 'Teacher'."""
    data = get(name)
    return data["name"] if data else str(name or "normal").title()


__all__ = ["DIR", "current", "display", "files", "folder", "get", "names"]
