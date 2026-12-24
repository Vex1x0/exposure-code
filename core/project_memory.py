"""Long-term project notes the user asks Exposure to remember."""
import json
import os

from core import log_error, memory

MAX_ITEMS = 100


def _file():
    return os.path.join(os.path.dirname(memory.SESSIONS_DIR),
                        "project_memory.json")


def load():
    try:
        with open(_file(), "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return []
    except Exception as error:
        log_error("read project memory", error)
        return []
    if not isinstance(data, list):
        return []
    return [str(item) for item in data if str(item).strip()]


def save(items):
    try:
        os.makedirs(os.path.dirname(_file()), exist_ok=True)
        with open(_file(), "w", encoding="utf-8") as f:
            json.dump(items[:MAX_ITEMS], f, indent=2, ensure_ascii=False)
            f.write("\n")
    except Exception as error:
        log_error("save project memory", error)


def add(text):
    """Remember one note. Returns the clean note or None."""
    clean = " ".join(str(text or "").split())
    if not clean:
        return None
    items = load()
    if clean not in items:
        items.append(clean[:500])
        save(items)
    return clean[:500]


def clear():
    save([])


def summary(limit=20):
    """Short lines for the system prompt."""
    items = load()
    if not items:
        return ""
    return "\n".join("- " + item for item in items[-limit:])


__all__ = ["add", "clear", "load", "save", "summary"]
