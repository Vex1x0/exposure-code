"""EXPOSURE.md: the behavior file of EXPOSURE CODE.

It holds three true/false settings and free instructions for the AI:

    guardrail = true        # safe commands only, ask before running
    confirm_write = true    # ask before file create / edit / delete
    auto_fix = true         # agent mode fixes a failed test by itself

    ## Instructions
    Your own rules, added to the system prompt.

The workspace file wins. If a workspace has none, the one in the app folder
is used, and the defaults apply when both are missing.
"""
import os
import re

from core import BASE_DIR, log_error

NAME = "EXPOSURE.md"
BOOL_SETTINGS = ("guardrail", "confirm_write", "auto_fix", "auto_switch")
SETTINGS = BOOL_SETTINGS
DEFAULTS = {"guardrail": True, "confirm_write": True, "auto_fix": True,
            "auto_switch": False, "personality": "normal"}

_SETTING_RE = re.compile(
    r"^\s*(?:[-*]\s*)?([A-Za-z_]+)\s*[:=]\s*(true|false|on|off|yes|no)\s*$",
    re.I)
_PERSONALITY_RE = re.compile(
    r"^\s*(?:[-*]\s*)?personality\s*[:=]\s*([\w.-]+)\s*$", re.I)
_HEADING_RE = re.compile(r"^\s*#+\s*Instructions\s*$", re.I)
_TRUE = {"true", "on", "yes"}

_cache = None


def template(settings=None, instructions=None, personality_name=None):
    """The starter EXPOSURE.md text."""
    values = dict(DEFAULTS)
    values.update(settings or {})
    if personality_name:
        values["personality"] = personality_name
    body = instructions if instructions is not None else ""

    def flag(key):
        return "true" if values.get(key) else "false"

    return (
        "# EXPOSURE.md - behavior of EXPOSURE CODE\n"
        "# Change a setting to true or false, save, then Ctrl+P > Reload behavior.\n"
        "\n"
        f"guardrail = {flag('guardrail')}\n"
        f"confirm_write = {flag('confirm_write')}\n"
        f"auto_fix = {flag('auto_fix')}\n"
        f"auto_switch = {flag('auto_switch')}\n"
        f"personality = {values.get('personality') or 'normal'}\n"
        "\n"
        "## Instructions\n"
        "# Your own rules for the AI go here (added to the system prompt).\n"
        f"{body}\n"
    )


def workspace_root():
    """The folder the AI works in (falls back to the current folder)."""
    try:
        from tools import get_root
        return get_root()
    except Exception:
        return os.getcwd()


def workspace_path():
    """EXPOSURE.md inside the workspace folder."""
    return os.path.join(workspace_root(), NAME)


def path():
    """The file in use: workspace first, then the app folder."""
    first = workspace_path()
    if os.path.isfile(first):
        return first
    return os.path.join(BASE_DIR, NAME)


def parse(text):
    """Read settings and instructions from EXPOSURE.md text."""
    settings = dict(DEFAULTS)
    instructions = []
    in_instructions = False
    for line in str(text or "").splitlines():
        if _HEADING_RE.match(line):
            in_instructions = True
            continue
        if in_instructions:
            if line.strip() and not line.lstrip().startswith("#"):
                instructions.append(line.rstrip())
            continue
        persona = _PERSONALITY_RE.match(line)
        if persona:
            settings["personality"] = persona.group(1).lower()
            continue
        match = _SETTING_RE.match(line)
        if match and match.group(1).lower() in BOOL_SETTINGS:
            key = match.group(1).lower()
            settings[key] = match.group(2).lower() in _TRUE
    settings["instructions"] = "\n".join(instructions).strip()
    return settings


def load(force=False):
    """Parsed behavior (cached until force or a toggle)."""
    global _cache
    if _cache is not None and not force:
        return _cache
    file = path()
    text = ""
    try:
        with open(file, "r", encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        pass
    except Exception as error:
        log_error("read EXPOSURE.md", error)
    _cache = parse(text)
    _cache["path"] = file
    return _cache


def guardrail():
    return bool(load().get("guardrail"))


def confirm_write():
    return bool(load().get("confirm_write"))


def auto_fix():
    return bool(load().get("auto_fix"))


def auto_switch():
    return bool(load().get("auto_switch"))


def personality_name():
    return str(load().get("personality") or "normal")


def write(values):
    """Save settings (and instructions) to the workspace EXPOSURE.md."""
    global _cache
    current = load()
    merged = {key: values.get(key, current.get(key, DEFAULTS[key]))
              for key in BOOL_SETTINGS}
    instructions = values.get("instructions", current.get("instructions", ""))
    persona = str(values.get("personality", current.get("personality",
                                                       "normal")))
    file = workspace_path()
    try:
        os.makedirs(os.path.dirname(file), exist_ok=True)
        with open(file, "w", encoding="utf-8") as f:
            f.write(template(merged, instructions, persona))
    except Exception as error:
        log_error("write EXPOSURE.md", error)
        return None
    _cache = None
    load(force=True)
    return file


def ensure_template():
    """Create the workspace EXPOSURE.md when it is missing. Returns its path."""
    file = workspace_path()
    if os.path.isfile(file):
        return file
    return write({}) or file


def toggle(key):
    """Flip one true/false setting, save it, and return the new value."""
    if key not in BOOL_SETTINGS:
        return None
    new = not bool(load().get(key))
    if write({key: new}) is None:
        return None
    return new


def set_personality(name):
    """Save the selected personality in EXPOSURE.md. Returns True on success."""
    return write({"personality": str(name or "normal")}) is not None


def summary(data=None):
    """One line like: GUARDRAIL ON | CONFIRM WRITE ON | AUTO FIX OFF."""
    data = data or load()
    parts = []
    for key in SETTINGS:
        label = key.replace("_", " ").upper()
        parts.append(f"{label} {'ON' if data.get(key) else 'OFF'}")
    return " | ".join(parts)


__all__ = ["BOOL_SETTINGS", "DEFAULTS", "NAME", "SETTINGS", "auto_fix",
           "auto_switch", "confirm_write", "ensure_template", "guardrail",
           "load", "parse", "path", "personality_name", "set_personality",
           "summary", "template", "toggle", "workspace_path", "write"]
