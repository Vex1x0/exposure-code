"""Commands: /edit and /create. The AI writes the file, you confirm with y/n."""
from core.brain import extract_code, generate
from tools.create_file import create_file
from tools.edit_file import edit_file
from tools.read_file import read_file
from ui import terminal

EDIT_SYSTEM = ("You edit one file. Reply with ONLY the full new content of the "
               "file inside one code block. No explanation.")
CREATE_SYSTEM = ("You write one file. Reply with ONLY the full content of the "
                 "file inside one code block. No explanation.")


def cmd_edit(arg, state):
    parts = arg.split(maxsplit=1)
    if len(parts) < 2:
        terminal.error("Usage: /edit <file> <instruction>")
        return
    path, instruction = parts
    old = read_file(path, max_chars=None)
    terminal.dim("Asking the AI...")
    user = f"File: {path}\n\n```\n{old}\n```\n\nInstruction: {instruction}"
    new = extract_code(generate(EDIT_SYSTEM, user, state))
    edit_file(path, new)


def cmd_create(arg, state):
    parts = arg.split(maxsplit=1)
    if not parts:
        terminal.error("Usage: /create <file>")
        return
    path = parts[0]
    if len(parts) > 1:
        instruction = parts[1]
    else:
        instruction = terminal.ask_text("What should the file contain? (Enter = empty file): ")
    if not instruction.strip():
        create_file(path, "")
        return
    terminal.dim("Asking the AI...")
    user = f"File name: {path}\nTask: {instruction}"
    content = extract_code(generate(CREATE_SYSTEM, user, state))
    create_file(path, content)
