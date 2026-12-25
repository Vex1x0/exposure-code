"""Command: /help, shown as a clean table."""
from ui import terminal
from ui.colors import AMBER, BOLD, DARK, GREY, YELLOW, paint

ROWS = [
    ("/help", "show this help"),
    ("/mcp [reload]", "show MCP servers, enable/disable, tools (status only)"),
    ("/account [status]", "account/paid features (all OFF by default)"),
    ("/model", "show the model list, pick a number"),
    ("/read <file>", "show a file with line numbers"),
    ("/list", "list project files"),
    ("/open <path>", "change the workspace folder"),
    ("/edit <file> <instruction>", "AI edits a file (diff, then y/n)"),
    ("/create <file>", "AI creates a file (preview, then y/n)"),
    ("/run <command>", "run a command (asks y/n first)"),
    ("/clear", "clear the screen and the chat memory"),
    ("/undo", "restore the last file edit"),
    ("/rollback [n]", "restore the last n file edits"),
    ("/index [build|search]", "codebase index: build, search or stats"),
    ("/secrets", "scan project files for keys (no values shown)"),
    ("/git [cmd]", "status, diff, log, add, commit, branch, checkout"),
    ("/test [args]", "run project tests (AI fixes a failure if auto fix is on)"),
    ("/permission [mode]", "ask / read / full"),
    ("/sandbox", "show command sandbox limits"),
    ("/remember <fact>", "save a project fact for every chat"),
    ("/memory [clear]", "show or clear project memory"),
    ("/route <text>", "show which model the router picks"),
    ("/tokens", "show context and token usage"),
    ("/image <path>", "send a local image to the vision model"),
    ("/screenshot [code]", "capture the screen (code = UI to code)"),
    ("/lint [path]", "check syntax and simple style issues"),
    ("/structure [path]", "list imports, functions and classes"),
    ("/format <file>", "clean whitespace (diff + y/n + backup)"),
    ("/diff [path]", "show git diff"),
    ("/config [get|set|reset]", "view or change config.json settings"),
    ("/update", "check for updates and install safely (asks first)"),
    ("/export [n] [md|json] [path]", "export a session transcript"),
    ("/import <file>", "import a .md or .json transcript"),
    ("/new [name]", "start a new session"),
    ("/sessions", "list all sessions"),
    ("/switch <number>", "switch to a session"),
    ("/rename <name>", "rename the current session"),
    ("/delete <number>", "delete a session (asks y/n)"),
    ("/exit", "quit"),
]

KEYS = [
    ("Ctrl+P", "open the commands menu"),
    ("Ctrl+C", "copy selected text (or cancel when nothing is selected)"),
    ("Ctrl+V", "paste text or an image"),
    ("Ctrl+O", "expand the last long paste block"),
    ("Ctrl+Shift+O", "delete the last long paste block"),
    ("Right click", "copy a selection, or paste"),
    ("Ctrl+M / Alt+M", "mouse mode: chat-only themed / native (sidebar hidden, 15s)"),
    ("Ctrl+Tab", "switch to the next session tab"),
    ("Double click tab", "rename that session"),
    ("Switch theme", "16 themes, Tokyo Night default (Ctrl+P menu)"),
    ("Open folder", "change workspace (Ctrl+P menu)"),
    ("Recent folders", "pick a recent workspace (Ctrl+P menu)"),
    ("Reset usage", "clear today's API counters (Ctrl+P menu)"),
    ("Switch personality", "teacher, lazy, hacker, yandere... (Ctrl+P menu)"),
    ("Open EXPOSURE.md", "edit the behavior file (Ctrl+P menu)"),
    ("Reload behavior", "re-read EXPOSURE.md (Ctrl+P menu)"),
    ("Guardrail: ON/OFF", "safe commands, ask before run (Ctrl+P menu)"),
    ("Confirm write: ON/OFF", "ask before file changes (Ctrl+P menu)"),
    ("Auto fix: ON/OFF", "agent fixes a failed test (Ctrl+P menu)"),
    ("Auto switch: ON/OFF", "pick the model for each message (Ctrl+P menu)"),
    ("Agent mode: ON/OFF", "plan, read, edit, test loop (Ctrl+P menu)"),
]


def _print_table(title, header, rows, name_width):
    """One clean table: command yellow, description grey."""
    terminal.raw()
    terminal.raw(paint(title, BOLD + YELLOW))
    if terminal.width() < 60:
        terminal.raw(paint("  " + "-" * max(10, terminal.width() - 4), DARK))
        for name, text in rows:
            terminal.raw("  " + paint(name, YELLOW))
            for line in terminal.wrap_lines(text, terminal.width() - 6):
                terminal.raw("    " + paint(line, GREY))
        return
    terminal.raw(paint("  " + header.ljust(name_width) + "WHAT IT DOES", AMBER))
    terminal.raw(paint("  " + "-" * max(10, terminal.width() - 4), DARK))
    for name, text in rows:
        terminal.raw("  " + paint(name.ljust(name_width), YELLOW) + paint(text, GREY))


def cmd_help(arg, state):
    name_width = max(len(name) for name, _ in ROWS + KEYS) + 2
    _print_table("COMMANDS", "COMMAND", ROWS, name_width)
    _print_table("KEYS & UI", "KEY", KEYS, name_width)
    terminal.raw()
    terminal.dim("Or type a normal message to chat. The AI reads your files by itself.")

