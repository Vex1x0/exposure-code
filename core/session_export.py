"""Export and import sessions as Markdown or JSON, with secret redaction."""
import json
import os
import re
from datetime import datetime

from core import log_error, memory
from tools import ToolError

MAX_BYTES = 5_000_000
MAX_MESSAGES = 2000

REDACT = [
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\bgsk_[A-Za-z0-9]{20,}"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(
        r"(?i)\b(api[_-]?key|token|secret|password|authorization|auth[_-]?key)"
        r"\b(\s*[:=]\s*['\"]?)([A-Za-z0-9_\-./+=]{8,})"),
]

ROLE_HEAD = re.compile(r"^##\s+(YOU|EXPOSURE|USER|ASSISTANT)\s*$")


def redact(text):
    """Replace key-like values with [REDACTED]. Never echo the original."""
    out = "" if text is None else str(text)
    for pattern in REDACT:
        if pattern.groups >= 3:
            out = pattern.sub(lambda m: m.group(1) + m.group(2) + "[REDACTED]",
                              out)
        else:
            out = pattern.sub("[REDACTED]", out)
    return out


def _pick_session(number):
    sessions = memory.list_sessions()
    if not sessions:
        raise ToolError("No sessions yet. Use /new to start one.")
    if number is None:
        active = memory.active_session()
        for item in sessions:
            if item["file"] == (active or {}).get("file"):
                return item
        return sessions[-1]
    if not 1 <= number <= len(sessions):
        raise ToolError(f"No session with that number (1-{len(sessions)}). "
                        "Use /sessions")
    return sessions[number - 1]


def _safe_name(name):
    clean = re.sub(r"[^A-Za-z0-9 _-]", "", str(name or "session")).strip()
    return clean[:40] or "session"


def _iter_messages(messages):
    """Yield (role, content) from dict or [role, content] messages."""
    for item in messages or []:
        if isinstance(item, dict):
            yield str(item.get("role") or "user"), str(item.get("content") or "")
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            yield str(item[0]), str(item[1])


def to_markdown(session):
    """Human-readable transcript of one session."""
    lines = ["# " + redact(session.get("name", "Session"))]
    for key in ("created_at", "updated_at", "workspace"):
        if session.get(key):
            lines.append(f"- {key}: {redact(session[key])}")
    lines.append("")
    for role, content in _iter_messages(session.get("messages")):
        label = "YOU" if str(role).upper() in ("user", "you") else "EXPOSURE"
        lines.append(f"## {label}")
        lines.append(redact(content).strip())
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def to_json(session):
    clean = {key: redact(value) for key, value in session.items()
             if key != "file"}
    clean["messages"] = [[role, redact(content)]
                         for role, content in _iter_messages(
                             session.get("messages"))]
    clean["format"] = "exposure-session-v1"
    clean["exported_at"] = datetime.now().isoformat(timespec="seconds")
    return json.dumps(clean, indent=2, ensure_ascii=False) + "\n"


def export_session(number=None, path=None, fmt="md"):
    """Write one session to path (default memory/exports/). Returns the path."""
    session = _pick_session(number)
    fmt = str(fmt or "md").lower().strip(".")
    if fmt not in ("md", "markdown", "json"):
        raise ToolError("Format must be md or json.")
    text = to_json(session) if fmt == "json" else to_markdown(session)
    if path:
        full = os.path.abspath(os.path.expanduser(str(path)))
    else:
        export_dir = os.path.join(os.path.dirname(memory.SESSIONS_DIR),
                                  "exports")
        os.makedirs(export_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        full = os.path.join(export_dir,
                            f"{_safe_name(session['name'])}-{stamp}."
                            f"{'json' if fmt == 'json' else 'md'}")
    try:
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)
    except OSError as error:
        raise ToolError(f"Could not write export: {error}")
    return full


def _messages_from_json(data):
    messages = data.get("messages", [])
    if not isinstance(messages, list):
        raise ToolError("Invalid session file: messages must be a list.")
    out = []
    for item in messages[:MAX_MESSAGES]:
        if isinstance(item, dict):
            role = str(item.get("role") or "user")
            content = str(item.get("content") or "")
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            role, content = str(item[0]), str(item[1])
        else:
            continue
        if role.lower() in ("user", "you"):
            role = "user"
        else:
            role = "assistant"
        if content.strip():
            out.append((role, content))
    return out


def _messages_from_markdown(text):
    out = []
    role = None
    buf = []
    for line in text.splitlines():
        match = ROLE_HEAD.match(line.strip())
        if match:
            if role and buf:
                body = "\n".join(buf).strip()
                if body:
                    out.append((role, body))
            role = "user" if match.group(1).upper() in ("YOU", "USER") \
                else "assistant"
            buf = []
        elif role and not line.startswith(("# ", "- created_at:",
                                           "- updated_at:", "- workspace:")):
            buf.append(line)
    if role and buf:
        body = "\n".join(buf).strip()
        if body:
            out.append((role, body))
    return out[:MAX_MESSAGES]


def import_session(path):
    """Import a JSON or Markdown transcript as a new session. Returns it."""
    full = os.path.abspath(os.path.expanduser(str(path or "")))
    try:
        if os.path.getsize(full) > MAX_BYTES:
            raise ToolError("File is too big to import (over 5 MB).")
        with open(full, "r", encoding="utf-8") as f:
            raw = f.read()
    except OSError as error:
        raise ToolError(f"Could not read import file: {error}")
    name = os.path.splitext(os.path.basename(full))[0]
    if full.lower().endswith(".json"):
        try:
            data = json.loads(raw)
        except ValueError as error:
            raise ToolError(f"Invalid JSON: {error}")
        if not isinstance(data, dict):
            raise ToolError("Invalid session JSON: expected an object.")
        name = str(data.get("name") or name)
        messages = _messages_from_json(data)
    else:
        first = raw.splitlines()[0].strip() if raw.splitlines() else ""
        if first.startswith("# "):
            name = first[2:].strip() or name
        messages = _messages_from_markdown(raw)
    if not messages:
        raise ToolError("No chat messages found in that file.")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    filename = f"session-import-{stamp}.json"
    payload = {
        "name": ("Imported: " + name)[:60],
        "messages": [[role, content] for role, content in messages],
        "workspace": None,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "named_by_user": True,
    }
    try:
        os.makedirs(memory.SESSIONS_DIR, exist_ok=True)
        with open(os.path.join(memory.SESSIONS_DIR, filename),
                  "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
            f.write("\n")
    except OSError as error:
        log_error("import session", error)
        raise ToolError(f"Could not save imported session: {error}")
    return {"file": filename, "name": payload["name"],
            "messages": payload["messages"], "workspace": None}


__all__ = ["export_session", "import_session", "redact", "to_json",
           "to_markdown"]
