"""Permission modes for file changes and commands.

    ask   - ask y/n before a write or a command (default)
    read  - never write, never run commands
    full  - no y/n prompt (the guardrail still blocks dangerous commands)
"""
import json
import os

from core import BASE_DIR, log_error

FILE = os.path.join(BASE_DIR, "memory", "permissions.json")
MODES = ("ask", "read", "full")
_mode = None


def load():
    global _mode
    if _mode is not None:
        return _mode
    _mode = "ask"
    try:
        with open(FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        value = str(data.get("mode", "ask")).lower()
        if value in MODES:
            _mode = value
    except FileNotFoundError:
        pass
    except Exception as error:
        log_error("read permissions", error)
    return _mode


def mode():
    return load()


def set_mode(value):
    """Change the mode and save it. Returns the mode or None."""
    global _mode
    value = str(value or "").strip().lower()
    if value not in MODES:
        return None
    _mode = value
    try:
        os.makedirs(os.path.dirname(FILE), exist_ok=True)
        with open(FILE, "w", encoding="utf-8") as f:
            json.dump({"mode": value}, f, indent=2)
            f.write("\n")
    except Exception as error:
        log_error("save permissions", error)
    return value


def can_write():
    return mode() != "read"


def needs_confirm():
    return mode() == "ask"


def summary():
    text = {"ask": "ASK before write/run",
            "read": "READ only (no write, no run)",
            "full": "FULL (no prompt, guardrail still on)"}
    return f"{mode().upper()} - {text.get(mode(), '')}"


__all__ = ["MODES", "can_write", "load", "mode", "needs_confirm", "set_mode",
           "summary"]
