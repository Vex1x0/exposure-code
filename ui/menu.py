"""Model menu: numbered list, current model highlighted yellow."""
from core import save_config
from ui import terminal
from ui.colors import BOLD, DARK, GREEN, GREY, ON_YELLOW, WHITE, YELLOW, paint


def pick_model(config):
    """Let the user choose a provider + model. Returns the label or None."""
    from providers import catalog

    entries = [(provider, name)
               for provider, names in catalog(config) for name in names]
    row_width = max(20, min(terminal.width() - 4, 64))
    terminal.raw()
    terminal.raw(paint("MODELS", BOLD + YELLOW)
          + paint("  current model is highlighted", DARK))
    current = (str(config.get("provider", "")).upper(), config.get("model"))
    for number, (provider, name) in enumerate(entries, 1):
        label = f"{provider} | {name}"
        row = f" {number:2}. {terminal.cut(label, row_width - 6)}"
        if (provider, name) == current:
            terminal.raw(paint(row.ljust(row_width), ON_YELLOW))
        else:
            terminal.raw(paint(row, WHITE))
    terminal.raw(paint("  enter a number, or press Enter to cancel", GREY))
    answer = terminal.ask_text("  number > ").strip()
    if not answer:
        return None
    if not answer.isdigit() or not 1 <= int(answer) <= len(entries):
        terminal.error("Not a valid number.")
        return None
    provider, name = entries[int(answer) - 1]
    config["provider"] = provider
    config["model"] = name
    config["manual_lock"] = True
    save_config(config)
    terminal.set_model(name)
    try:
        from providers import openrouter
        openrouter.reset_failures()
    except Exception:
        pass
    return f"{provider} | {name}"


def session_table(sessions, active_name=None):
    """Return a numbered session list with the active one highlighted."""
    name_width = max(len(s["name"]) for s in sessions)
    room = max(12, min(terminal.width() - 12, 48))
    lines = ["  " + "NO".ljust(5) + "SESSION".ljust(name_width + 2) + "MESSAGES"]
    for number, session in enumerate(sessions, 1):
        name = terminal.cut(session["name"], room)
        row = (f"  {number:<5}{name.ljust(room + 2)}"
               f"{len(session['messages']):>4}")
        if session["name"] == active_name:
            row = row.ljust(terminal.width() - 2)
            lines.append("  " + paint(row.rstrip(), GREEN))
        else:
            lines.append(row)
    return "\n".join(lines)

