"""Command: /model"""
from ui import menu, terminal


def cmd_model(arg, state):
    name = menu.pick_model(state["config"])
    if name:
        terminal.ok(f"Model saved to config.json: {name}")
