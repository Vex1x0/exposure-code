"""Command: /account - inspect or opt into account/paid features (default OFF)."""
from core import account
from ui import terminal


def cmd_account(arg, state):
    parts = str(arg or "").strip().split(maxsplit=1)
    action = parts[0].lower() if parts else "status"
    rest = parts[1].strip() if len(parts) > 1 else ""
    if action == "status":
        for line in account.status_lines():
            terminal.raw(line)
        return
    if action in ("enable", "disable"):
        if not rest:
            terminal.error("Usage: /account enable|disable <feature>")
            terminal.dim("Features: " + ", ".join(account.FEATURES))
            return
        result = account.set_enabled(rest, action == "enable")
        if result is None:
            terminal.error(f"Unknown feature: {rest}")
            terminal.dim("Features: " + ", ".join(account.FEATURES))
            return
        terminal.ok(f"{rest}: {'ON' if result else 'OFF'}")
        return
    if action == "feature":
        terminal.info(account.run_feature(rest))
        return
    terminal.error("Usage: /account [status | enable <feature> | "
                   "disable <feature> | feature <name>]")


__all__ = ["cmd_account"]
