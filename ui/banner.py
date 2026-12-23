"""Start header: one clean top bar, no ascii art."""
import os

from core import memory
from ui import terminal

VERSION = "1.0"


def show_banner(config, folder):
    """Print the top bar with the active session name."""
    model = config.get("model", "?")
    session = memory.session_name()
    terminal.set_model(model)
    terminal.set_session(session)
    terminal.raw()
    terminal.top_bar(folder, model, session)
    if not os.environ.get("OPENROUTER_API_KEY"):
        terminal.error("No API key. Add OPENROUTER_API_KEY to the .env file.")
    terminal.raw()
