"""Tool: run a shell command. Asks y/n first unless the guardrail is off."""
import subprocess

from core import behavior, permissions
from tools import ToolError, get_root, sandbox
from ui import terminal

TIMEOUT = sandbox.TIMEOUT
MAX_OUTPUT = sandbox.MAX_OUTPUT

DANGEROUS = ("format ", "shutdown", "mkfs", "diskpart", "rd /s", "rmdir /s",
             "del /s", "del /q", "rm -rf /", "remove-item -recurse")


def blocked_by_guardrail(command):
    """The dangerous part of a command, or None."""
    low = " " + command.lower().strip() + " "
    return next((word.strip() for word in DANGEROUS if word in low), None)


def run_command(command):
    """Run a command in the project folder (asks y/n when the guardrail is on)."""
    command = command.strip()
    if not command:
        raise ToolError("Empty command.")
    if not permissions.can_write():
        raise ToolError("Permission mode READ: commands are blocked "
                        "(/permission ask to allow).")

    terminal.action(f"run {command}")
    terminal.warn(f"This will run in: {get_root()}")
    risky = blocked_by_guardrail(command)
    if behavior.guardrail() and risky:
        raise ToolError(
            f"Guardrail blocked this command ({risky}). Turn the guardrail "
            "off in Ctrl+P if you really mean it.")
    if (behavior.guardrail() and permissions.needs_confirm()
            and not terminal.ask_yes_no("Run this command?")):
        terminal.info("Cancelled. Command not run.")
        return "Cancelled by user. Command was not run."

    try:
        code, output, _cut = sandbox.run(command, get_root(),
                                        timeout=TIMEOUT, max_output=MAX_OUTPUT)
    except subprocess.TimeoutExpired:
        terminal.error(f"Command stopped after {TIMEOUT} seconds.")
        return f"Error: command took longer than {TIMEOUT} seconds and was stopped."

    if output.strip():
        terminal.raw(output.rstrip())
    if code == 0:
        terminal.ok("Done (exit code 0).")
    else:
        terminal.warn(f"Command ended with exit code {code}.")
    return f"Exit code: {code}\n{output}"
