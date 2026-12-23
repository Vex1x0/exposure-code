"""Command: /clear"""
from core import memory
from tools import get_root
from ui import banner, terminal


def cmd_clear(arg, state):
    memory.clear_memory(state["history"])
    terminal.clear_screen()
    terminal.reset_tokens()
    banner.show_banner(state["config"], get_root())
    terminal.ok("Chat memory cleared.")
