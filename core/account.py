"""Account and paid features: all OFF by default, offline and crash-safe.

No account backend, login, sync or paid API is called in Alpha. Flags exist
only so a future release can opt in explicitly, one feature at a time.
"""
import json
import os

from core import log_error, memory

FEATURES = ("cloud_sync", "paid_models", "telemetry", "auto_update",
            "team_account")
LABELS = {
    "cloud_sync": "Cloud sync of sessions/settings",
    "paid_models": "Paid model tiers",
    "telemetry": "Usage telemetry",
    "auto_update": "Automatic updates",
    "team_account": "Team / shared account",
}
_state = None


def _path():
    """memory/account.json (follows SESSIONS_DIR so tests stay isolated)."""
    return os.path.join(os.path.dirname(memory.SESSIONS_DIR), "account.json")


def load():
    """Return {feature: bool}; every feature defaults to False."""
    global _state
    defaults = {name: False for name in FEATURES}
    if _state is not None:
        return dict(_state)
    try:
        with open(_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            for name in FEATURES:
                defaults[name] = data.get(name) is True
    except FileNotFoundError:
        pass
    except Exception as error:
        log_error("read account flags", error)
    _state = defaults
    return dict(defaults)


def _save(flags):
    global _state
    _state = dict(flags)
    try:
        os.makedirs(os.path.dirname(_path()), exist_ok=True)
        with open(_path(), "w", encoding="utf-8") as f:
            json.dump(flags, f, indent=2)
            f.write("\n")
    except Exception as error:
        log_error("save account flags", error)


def enabled(feature):
    return bool(load().get(str(feature or "").lower(), False))


def set_enabled(feature, value):
    """Explicitly opt in or out of one feature. Returns the new bool or None."""
    name = str(feature or "").strip().lower()
    if name not in FEATURES:
        return None
    flags = load()
    flags[name] = bool(value)
    _save(flags)
    return flags[name]


def enabled_features():
    flags = load()
    return [name for name in FEATURES if flags.get(name)]


def summary():
    active = enabled_features()
    if not active:
        return "OFF"
    return "ON (" + ", ".join(active) + ")"


def run_feature(feature, *args, **kwargs):
    """Safe placeholder: never contacts a network, never crashes."""
    name = str(feature or "").strip().lower()
    if name not in FEATURES:
        return "Unknown account feature. Use /account status."
    if not enabled(name):
        return f"{name} is OFF (all account features are off by default)."
    return f"{name} is enabled, but this Alpha build has no online backend."


def status_lines():
    flags = load()
    lines = ["Account features: " + summary()]
    for name in FEATURES:
        state = "ON" if flags[name] else "OFF"
        lines.append(f"  {name:<14} {state:<4}  {LABELS[name]}")
    lines.append("No login, sync or paid API is used in this Alpha build.")
    return lines


__all__ = ["FEATURES", "LABELS", "enabled", "enabled_features", "load",
           "run_feature", "set_enabled", "status_lines", "summary"]
