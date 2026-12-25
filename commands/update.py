"""Command: /update - safe self update (no force, no config overwrite)."""
from core import updater
from ui import terminal


def cmd_update(arg, state):
    """Check for updates and install only after confirmation."""
    terminal.info("Checking for Vex CLI updates...")
    result = updater.perform_update(confirm=terminal.ask_yes_no)

    for line in result.get("lines", []):
        if not line:
            terminal.raw("")
        elif line.startswith("- "):
            terminal.dim("  " + line)
        elif line.lower().startswith("what will be updated") or line.lower().startswith("local files"):
            terminal.warn(line)
        else:
            terminal.raw(line)

    message = result.get("message", "")
    if result.get("ok"):
        if result.get("updated"):
            terminal.ok(message)
        else:
            terminal.info(message)
    else:
        terminal.error(message)
