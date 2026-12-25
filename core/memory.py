"""Memory: save and load chat sessions and their history."""
import functools
import json
import os
import threading
from datetime import datetime

from core import BASE_DIR, log_error

MEMORY_DIR = os.path.join(BASE_DIR, "memory")
HISTORY_FILE = os.path.join(MEMORY_DIR, "history.json")
SESSIONS_DIR = os.path.join(MEMORY_DIR, "sessions")
INDEX_FILE = os.path.join(SESSIONS_DIR, "index.json")

_session = []  # messages of the active session
_active = None  # metadata for the active session
_ready = False

# The UI thread and worker threads both touch the globals above.
_LOCK = threading.RLock()


def _locked(func):
    """Run one memory function under the shared lock (re-entrant)."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        with _LOCK:
            return func(*args, **kwargs)
    return wrapper


def _stamp():
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def _read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except Exception as error:
        log_error(f"read {os.path.basename(path)}", error)
        return default


def _clean_messages(data):
    if not isinstance(data, list):
        return []
    return [{"role": m["role"], "content": m["content"]}
            for m in data
            if isinstance(m, dict) and "role" in m and "content" in m]


def _clean_workspace(value):
    """A saved workspace path, or None."""
    if not isinstance(value, str) or not value.strip():
        return None
    return os.path.realpath(os.path.expanduser(value.strip()))


def _session_files():
    try:
        os.makedirs(SESSIONS_DIR, exist_ok=True)
        return sorted(f for f in os.listdir(SESSIONS_DIR)
                      if f.startswith("session-") and f.endswith(".json"))
    except Exception as error:
        log_error("list sessions", error)
        return []


def _load_session_file(filename):
    """Read a session file. Old plain-list files are supported."""
    data = _read_json(os.path.join(SESSIONS_DIR, filename), [])
    if isinstance(data, list):
        return {"file": filename, "name": os.path.splitext(filename)[0],
                "messages": _clean_messages(data), "workspace": None}
    if isinstance(data, dict):
        name = str(data.get("name") or os.path.splitext(filename)[0])
        session = {"file": filename, "name": name,
                   "messages": _clean_messages(data.get("messages", [])),
                   "workspace": _clean_workspace(data.get("workspace"))}
        for key in ("named_by_user", "auto_named", "created_at", "updated_at"):
            if key in data:
                session[key] = data[key]
        summary = data.get("summary")
        if isinstance(summary, list):
            session["summary"] = [str(line) for line in summary]
        return session
    return {"file": filename, "name": os.path.splitext(filename)[0],
            "messages": [], "workspace": None}


def list_sessions():
    """Return all sessions, oldest first: {file, name, messages}."""
    return [_load_session_file(f) for f in _session_files()]


def _save_active():
    """Save the active session and its pointer (called after every turn)."""
    global _ready
    if not _active:
        return
    try:
        os.makedirs(SESSIONS_DIR, exist_ok=True)
        _active["updated_at"] = datetime.now().isoformat(timespec="seconds")
        payload = {k: v for k, v in _active.items() if k != "file"}
        payload["messages"] = _session
        _write_json(os.path.join(SESSIONS_DIR, _active["file"]), payload)
        _write_json(INDEX_FILE, {"file": _active["file"],
                                 "name": _active["name"]})
        _ready = True
    except Exception as error:
        log_error("save session", error)


def _ensure_ready():
    """Load the last session on first use, or create a fresh one."""
    global _active, _session, _ready
    if _ready:
        return
    sessions = list_sessions()
    index = _read_json(INDEX_FILE, {})
    wanted = index.get("file") if isinstance(index, dict) else None
    chosen = next((s for s in sessions if s["file"] == wanted), None)
    if chosen is None and sessions:
        chosen = sessions[-1]
    if chosen is None:
        chosen = new_session("Session 1")
    _active = chosen
    _session = list(chosen["messages"])
    _ready = True


def new_session(name=None, workspace=None):
    """Create and activate a session. Returns its metadata."""
    global _active, _session, _ready
    os.makedirs(SESSIONS_DIR, exist_ok=True)
    used = set(_session_files())
    stamp = _stamp()
    filename = f"session-{stamp}.json"
    counter = 2
    while filename in used:
        filename = f"session-{stamp}-{counter}.json"
        counter += 1
    now = datetime.now().isoformat(timespec="seconds")
    session = {"file": filename, "name": str(name or "New chat"),
               "created_at": now, "updated_at": now,
               "workspace": _clean_workspace(workspace), "messages": []}
    try:
        payload = {k: v for k, v in session.items() if k != "file"}
        _write_json(os.path.join(SESSIONS_DIR, filename), payload)
        _write_json(INDEX_FILE, {"file": filename, "name": session["name"]})
    except Exception as error:
        log_error("new session", error)
    _active = session
    _session = []
    _ready = True
    return session


def active_session():
    """Return metadata for the active session."""
    _ensure_ready()
    return _active


def session_name():
    """Name shown in the top bar."""
    _ensure_ready()
    return _active["name"] if _active else "New chat"


def set_session_workspace(path):
    """Remember the workspace folder of the active session."""
    _ensure_ready()
    full = _clean_workspace(path)
    if not full:
        return None
    _active["workspace"] = full
    _save_active()
    return full


def load_history():
    """Return messages from the last active session."""
    _ensure_ready()
    return list(_session)


def switch_session(number):
    """Activate a numbered session. Returns its metadata, or None."""
    global _active, _session
    sessions = list_sessions()
    if not 1 <= number <= len(sessions):
        return None
    chosen = sessions[number - 1]
    _active = chosen
    _session = list(chosen["messages"])
    try:
        _write_json(INDEX_FILE, {"file": chosen["file"],
                                 "name": chosen["name"]})
    except Exception as error:
        log_error("switch session", error)
    return chosen


def rename_session(name):
    """Rename the active session. Returns the clean name, or None."""
    global _active
    _ensure_ready()
    clean = " ".join(str(name or "").split())
    if not clean:
        return None
    _active["name"] = clean[:80]
    _active["named_by_user"] = True  # a manual name always wins
    _active.pop("auto_named", None)
    _save_active()
    return _active["name"]


TOPIC_FILLERS = (
    "please ", "can you ", "could you ", "would you ", "help me ",
    "i want to ", "i need to ", "i would like to ", "how do i ", "how to ",
    "what is ", "tell me ", "show me ",
)


def make_topic(text, limit=24):
    """Short session name from the first message (max limit characters)."""
    clean = " ".join(str(text or "").split()).strip("\"'` ")
    low = clean.lower()
    changed = True
    while changed and clean:  # "please can you help me ..." -> "..."
        changed = False
        for filler in TOPIC_FILLERS:
            if low.startswith(filler):
                clean = clean[len(filler):]
                low = clean.lower()
                changed = True
                break
    clean = clean.splitlines()[0].strip()
    clean = clean.strip(" .,:;!?-")
    if not clean:
        return ""
    if len(clean) > limit:
        cut = clean[:limit]
        if " " in cut:
            cut = cut[:cut.rfind(" ")]
        clean = cut.rstrip(" .,:;!?-")
    if not clean:
        return ""
    return clean[:1].upper() + clean[1:]


def auto_name_session(text):
    """Name a fresh session from its first message.

    It never replaces a manual name and never renames a session that
    already has messages. Returns the new name, or None.
    """
    _ensure_ready()
    if not _active or _session:
        return None
    if _active.get("named_by_user"):
        return None
    topic = make_topic(text)
    if not topic or topic == _active.get("name"):
        return None
    _active["name"] = topic
    _active["auto_named"] = True
    _save_active()
    return topic


def delete_session(number):
    """Delete a numbered session. Returns its name, or None."""
    global _active, _session, _ready
    sessions = list_sessions()
    if not 1 <= number <= len(sessions):
        return None
    chosen = sessions[number - 1]
    try:
        os.remove(os.path.join(SESSIONS_DIR, chosen["file"]))
    except FileNotFoundError:
        pass
    except Exception as error:
        log_error("delete session", error)
        return None
    if len(sessions) == 1:
        new_session("Session 1")
        return chosen["name"]
    if _active and _active["file"] == chosen["file"]:
        fallback = sessions[0] if number != 1 else sessions[1]
        _active = fallback
        _session = list(fallback["messages"])
        try:
            _write_json(INDEX_FILE, {"file": fallback["file"],
                                     "name": fallback["name"]})
        except Exception as error:
            log_error("delete session", error)
    return chosen["name"]


def session_count():
    _ensure_ready()
    return len(_session_files())


def _open_tabs_file():
    """memory/open_tabs.json (follows SESSIONS_DIR so tests stay isolated)."""
    return os.path.join(os.path.dirname(SESSIONS_DIR), "open_tabs.json")


def load_open_tabs():
    """Return saved open tab session files that still exist."""
    data = _read_json(_open_tabs_file(), [])
    if not isinstance(data, list):
        return []
    known = {s["file"] for s in list_sessions()}
    tabs = []
    for item in data:
        if isinstance(item, str) and item in known and item not in tabs:
            tabs.append(item)
    return tabs


def save_open_tabs(files):
    """Save the open tab session files (order is kept)."""
    tabs = []
    for item in files or []:
        if isinstance(item, str) and item and item not in tabs:
            tabs.append(item)
    try:
        os.makedirs(os.path.dirname(_open_tabs_file()), exist_ok=True)
        _write_json(_open_tabs_file(), tabs)
    except Exception as error:
        log_error("save open tabs", error)


# ---- API usage (today, per provider) ----------------------------------------

_usage_listener = None


def set_usage_listener(callback):
    """The UI registers a refresh function here."""
    global _usage_listener
    _usage_listener = callback


def _notify_usage():
    if _usage_listener is None:
        return
    try:
        _usage_listener()
    except Exception as error:
        log_error("usage listener", error)


def _usage_file():
    """memory/usage.json (follows SESSIONS_DIR so tests stay isolated)."""
    return os.path.join(os.path.dirname(SESSIONS_DIR), "usage.json")


def _today():
    return datetime.now().strftime("%Y-%m-%d")


def load_usage():
    """Today's usage. A new day starts from zero automatically."""
    data = _read_json(_usage_file(), {})
    if not isinstance(data, dict) or data.get("date") != _today():
        return {"date": _today(), "providers": {}}
    providers = data.get("providers")
    if not isinstance(providers, dict):
        providers = {}
    return {"date": data["date"], "providers": providers}


def save_usage(data):
    try:
        os.makedirs(os.path.dirname(_usage_file()), exist_ok=True)
        _write_json(_usage_file(), data)
    except Exception as error:
        log_error("save usage", error)


def note_usage(provider, amount=1, status=None, model=None, elapsed=None,
               estimated=None, **tokens):
    """Count one request for a provider today, with optional token breakdown.

    tokens may include input, output, reasoning, cache_read, cache_write.
    ``used`` stays a plain int so existing callers/tests keep working.
    """
    with _LOCK:
        data = load_usage()
        name = str(provider or "").upper()
        record = data["providers"].setdefault(name, {"used": 0})
        try:
            record["used"] = int(record.get("used", 0)) + max(0, int(amount))
        except (TypeError, ValueError):
            record["used"] = max(0, int(amount))
        if status is not None:
            record["status"] = int(status)
        output = tokens.get("output")
        for key in ("input", "output", "reasoning", "cache_read", "cache_write"):
            value = tokens.get(key)
            if value is not None:
                try:
                    record[key] = int(record.get(key, 0)) + max(0, int(value))
                except (TypeError, ValueError):
                    record[key] = max(0, int(value))
        if model is not None:
            record["last_model"] = model
        if elapsed and output is not None:
            try:
                record["speed"] = round(int(output) / float(elapsed), 2)
            except (TypeError, ValueError, ZeroDivisionError):
                pass
        if estimated is not None:
            record["estimated"] = bool(estimated)
        save_usage(data)
    # The listener may call back into the UI thread, so it runs with no lock.
    _notify_usage()
    return record


def provider_stats(name):
    """Aggregated usage stats for one provider today."""
    data = load_usage()
    return data.get("providers", {}).get(str(name or "").upper(), {})


def note_step(provider):
    """Count one model call in the active session (resets on new session)."""
    _ensure_ready()
    if not _active:
        return
    steps = _active.setdefault("steps", {})
    name = str(provider or "").upper()
    steps[name] = int(steps.get(name, 0)) + 1
    _save_active()


def session_steps():
    """Model calls per provider in the active session."""
    _ensure_ready()
    if not _active:
        return {}
    return dict(_active.get("steps") or {})


def reset_usage():
    """Start today's counters again from zero."""
    with _LOCK:
        data = {"date": _today(), "providers": {}}
        save_usage(data)
    _notify_usage()
    return data


def load_summary():
    """Short notes about old messages of the active session (last 2000 chars)."""
    _ensure_ready()
    lines = _active.get("summary") if _active else None
    if not isinstance(lines, list):
        return ""
    return "\n".join(str(line) for line in lines).strip()[-2000:]


def _write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def compact(history, max_messages):
    """Keep the newest messages. Old ones become short lines in the session summary."""
    if len(history) <= max_messages:
        return history
    cut = len(history) - max_messages
    while cut < len(history) and history[cut]["role"] != "user":
        cut += 1  # start the kept part with a user message
    old, kept = history[:cut], history[cut:]
    lines = []
    for message in old:
        role = message.get("role")
        text = " ".join(str(message.get("content", "")).split())[:100]
        if not text:
            continue
        if role == "user":
            lines.append("- user asked: " + text)
        elif role == "assistant":
            lines.append("- AI answered: " + text)
    if lines:
        try:
            _ensure_ready()
            before = _active.get("summary")
            before = before if isinstance(before, list) else []
            _active["summary"] = (before + lines)[-40:]
            _save_active()
        except Exception as error:
            log_error("compact", error)
    return kept


def add_turn(history, user_text, assistant_text, max_messages):
    """Add one question and answer, then save everything."""
    _ensure_ready()
    turn = [{"role": "user", "content": user_text},
            {"role": "assistant", "content": assistant_text}]
    history.extend(turn)
    _session.extend(turn)
    history[:] = compact(history, max_messages)
    try:
        os.makedirs(MEMORY_DIR, exist_ok=True)
        _write_json(HISTORY_FILE, history)
    except Exception as error:
        log_error("add_turn", error)
    _save_active()


def clear_memory(history):
    """Forget the active session's chat and its summary."""
    _ensure_ready()
    history.clear()
    _session.clear()
    _active.pop("summary", None)
    try:
        os.makedirs(MEMORY_DIR, exist_ok=True)
        _write_json(HISTORY_FILE, [])
    except Exception as error:
        log_error("clear_memory", error)
    _save_active()


# Lock every memory function at the boundary: the UI thread and worker
# threads share the session globals above. RLock, so nested calls are safe.
for _name in (
        "_save_active", "_ensure_ready", "list_sessions", "new_session",
        "active_session", "session_name", "set_session_workspace",
        "load_history", "switch_session", "rename_session",
        "auto_name_session", "delete_session", "session_count",
        "load_open_tabs", "save_open_tabs", "load_usage", "save_usage",
        "load_summary", "compact", "add_turn", "clear_memory"):
    globals()[_name] = _locked(globals()[_name])
