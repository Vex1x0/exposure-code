"""Command: /run"""
from tools.run_command import run_command
from ui import terminal


def cmd_run(arg, state):
    if not arg.strip():
        terminal.error("Usage: /run <command>")
        return
    run_command(arg)  # asks y/n by itself
