"""Command: /config - view and safely change config.json settings."""
from core import DEFAULT_CONFIG, NUMERIC_KEYS, save_config
from core.session_export import redact
from ui import terminal

BOOL_KEYS = {"stream", "agent", "manual_lock"}
TEXT_KEYS = {"provider", "model", "brain", "theme"}
ALLOWED = set(TEXT_KEYS) | set(BOOL_KEYS) | set(NUMERIC_KEYS) | {"models"}


def _show(config):
    terminal.raw("Config settings:")
    for key in ("provider", "model", "brain", "theme", "stream", "agent",
                "manual_lock", "timeout", "max_history", "max_rounds",
                "context_limit", "max_file_chars"):
        value = redact(config.get(key, DEFAULT_CONFIG.get(key)))
        terminal.raw(f"  {key:<16} {value}")
    models = config.get("models") or []
    terminal.raw(f"  {'models':<16} {len(models)} model(s)")
    terminal.dim("Usage: /config [get <key> | set <key> <value> | reset]")


def _parse_bool(value):
    low = str(value).strip().lower()
    if low in ("1", "true", "yes", "on"):
        return True
    if low in ("0", "false", "no", "off"):
        return False
    return None


def cmd_config(arg, state):
    parts = str(arg or "").split()
    config = state["config"]
    if not parts:
        _show(config)
        return
    action = parts[0].lower()

    if action == "reset":
        defaults = dict(DEFAULT_CONFIG)
        defaults["models"] = config.get("models") or defaults["models"]
        state["config"].clear()
        state["config"].update(defaults)
        save_config(state["config"])
        terminal.ok("Config reset to defaults (model list kept).")
        return

    if action == "get" and len(parts) == 2:
        key = parts[1].lower()
        if key not in ALLOWED:
            terminal.error(f"Unknown key: {key}")
            return
        value = config.get(key, DEFAULT_CONFIG.get(key))
        terminal.raw(f"{key} = {redact(value)}")
        return

    if action == "set" and len(parts) >= 3:
        key = parts[1].lower()
        value = " ".join(parts[2:]).strip()
        if key not in ALLOWED:
            terminal.error("Unknown key. Allowed: " + ", ".join(sorted(ALLOWED)))
            return
        if key in BOOL_KEYS:
            parsed = _parse_bool(value)
            if parsed is None:
                terminal.error("Use true or false for " + key)
                return
            value = parsed
        elif key in NUMERIC_KEYS:
            try:
                parsed = int(value)
                if parsed <= 0:
                    raise ValueError
            except ValueError:
                terminal.error(f"Use a positive whole number for {key}")
                return
            value = parsed
        elif key == "models":
            value = [item.strip() for item in value.split(",") if item.strip()]
            if not value:
                terminal.error("Provide at least one model name.")
                return
        elif key in TEXT_KEYS and not value:
            terminal.error("Value cannot be empty.")
            return
        config[key] = value
        save_config(config)
        terminal.ok(f"Set {key} = {redact(value)}")
        return

    terminal.error("Usage: /config [get <key> | set <key> <value> | reset]")


__all__ = ["cmd_config"]
