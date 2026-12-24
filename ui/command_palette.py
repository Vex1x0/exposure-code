"""Command palette and small modal lists for the Textual UI."""
from rich.style import Style
from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, Static

SELECTED = Style(color="#0a0a0a", bgcolor="#ffd400", bold=True)

# These entries stay in the palette when clicked: the label shows the new state.
TOGGLE_KEYS = {"guardrail", "confirm_write", "auto_fix", "auto_switch",
               "agent", "permission"}

MOVE_BINDINGS = [
    Binding("escape", "close", "Close", priority=True),
    Binding("up", "up", "Up", show=False, priority=True),
    Binding("down", "down", "Down", show=False, priority=True),
    Binding("enter", "open", "Open", show=False, priority=True),
]


def join_lines(lines):
    """Join Rich Text rows without losing per-row styles."""
    out = Text()
    for index, line in enumerate(lines):
        if index:
            out.append("\n")
        out.append(line)
    return out


def _flag(value):
    return "ON" if value else "OFF"


def palette_items(data, agent=False, permission="ask", account="OFF"):
    """The Ctrl+P list with the current state written in every label."""
    data = data or {}
    return [
        ("Switch model", "model"),
        ("Switch personality", "personality"),
        ("New session", "new"),
        ("Switch session", "session"),
        ("Open settings", "settings"),
        ("View status", "status"),
        ("Switch theme", "theme"),
        ("Thinking mode", "thinking"),
        ("Fast mode", "fast"),
        (f"Agent mode: {_flag(agent)}", "agent"),
        ("Open EXPOSURE.md", "open_behavior"),
        ("Reload behavior", "reload_behavior"),
        (f"Guardrail: {_flag(data.get('guardrail'))}", "guardrail"),
        (f"Confirm write: {_flag(data.get('confirm_write'))}", "confirm_write"),
        (f"Auto fix: {_flag(data.get('auto_fix'))}", "auto_fix"),
        (f"Auto switch: {_flag(data.get('auto_switch'))}", "auto_switch"),
        (f"Permission: {permission}", "permission"),
        ("Run tests", "run_tests"),
        ("Lint project", "lint"),
        ("Scan secrets", "secrets"),
        ("Build code index", "index"),
        ("Show project memory", "memory"),
        ("Export chat", "export"),
        (f"Account: {account}", "account"),
        ("Open folder", "open_folder"),
        ("Recent folders", "recent_folders"),
        ("Reset usage", "reset_usage"),
        ("Help", "help"),
    ]


class CommandPaletteScreen(ModalScreen):
    """ctrl+p popup: search, arrow keys and Enter to select."""

    BINDINGS = MOVE_BINDINGS

    def __init__(self, items=None, on_toggle=None):
        super().__init__()
        self.items = list(items or [])
        self.on_toggle = on_toggle
        self.search = ""
        self.index = 0
        self._done = False

    def compose(self):
        with Vertical(classes="palette"):
            yield Static("COMMANDS", classes="palette-title")
            yield Input(
                placeholder="Search commands...",
                id="palette-search",
                classes="palette-search",
            )
            yield Static("", id="palette-list", classes="palette-list")
            yield Static("up/down select | enter open | esc close", classes="hint")

    def on_mount(self):
        self.query_one("#palette-search", Input).focus()
        self.render_list()

    @property
    def filtered(self):
        query = self.search.lower().strip()
        return [(label, key) for label, key in self.items
                if query in label.lower()]

    @on(Input.Changed, "#palette-search")
    def _filter(self, event):
        self.search = event.value
        self.index = 0
        self.render_list()

    @on(Input.Submitted, "#palette-search")
    def _submit(self, event):
        self.action_open()

    def render_list(self):
        items = self.filtered
        self.index = min(self.index, max(0, len(items) - 1))
        rows = []
        for number, (label, _key) in enumerate(items):
            if number == self.index:
                rows.append(Text("> " + label, style=SELECTED))
            else:
                rows.append(Text("  " + label, style="#888888"))
        if not rows:
            rows.append(Text("  (no commands)", style="#888888"))
        self.query_one("#palette-list", Static).update(join_lines(rows))

    def action_up(self):
        self.index = max(0, self.index - 1)
        self.render_list()

    def action_down(self):
        self.index = min(max(0, len(self.filtered) - 1), self.index + 1)
        self.render_list()

    def action_open(self):
        if self._done or not self.filtered:
            return
        key = self.filtered[self.index][1]
        if self.on_toggle is not None and key in TOGGLE_KEYS:
            updated = self.on_toggle(key)
            if updated:
                self.items = list(updated)
                self.render_list()
            return
        self._done = True
        self.dismiss(key)

    def action_close(self):
        if self._done:
            return
        self._done = True
        self.dismiss(None)


class ListMenuScreen(ModalScreen):
    """Generic numbered selector used for models and sessions."""

    TITLE = "SELECT"

    BINDINGS = MOVE_BINDINGS

    def __init__(self, items):
        super().__init__()
        self.items = list(items)
        self.search = ""
        self.index = 0
        self._done = False

    def compose(self):
        with Vertical(classes="palette wide"):
            yield Static(self.TITLE, classes="palette-title")
            yield Input(
                placeholder="Type to filter...",
                id="list-search",
                classes="palette-search",
            )
            yield Static("", id="list-items", classes="palette-list")
            yield Static("up/down select | enter open | esc close", classes="hint")

    def on_mount(self):
        self.query_one("#list-search", Input).focus()
        self.render_list()

    @property
    def filtered(self):
        query = self.search.lower().strip()
        return [item for item in self.items if query in item[0].lower()]

    @on(Input.Changed, "#list-search")
    def _filter(self, event):
        self.search = event.value
        self.index = 0
        self.render_list()

    @on(Input.Submitted, "#list-search")
    def _submit(self, event):
        self.action_open()

    def render_list(self):
        items = self.filtered
        self.index = min(self.index, max(0, len(items) - 1))
        rows = []
        for number, (label, _value) in enumerate(items):
            if number == self.index:
                rows.append(Text("> " + label, style=SELECTED))
            else:
                rows.append(Text("  " + label, style="#888888"))
        if not rows:
            rows.append(Text("  (no matches)", style="#888888"))
        self.query_one("#list-items", Static).update(join_lines(rows))

    def action_up(self):
        self.index = max(0, self.index - 1)
        self.render_list()

    def action_down(self):
        self.index = min(max(0, len(self.filtered) - 1), self.index + 1)
        self.render_list()

    def action_open(self):
        if self._done or not self.filtered:
            return
        self._done = True
        self.dismiss(self.filtered[self.index][1])

    def action_close(self):
        if self._done:
            return
        self._done = True
        self.dismiss(None)


class ModelScreen(ListMenuScreen):
    TITLE = "SWITCH MODEL"

    def __init__(self, config):
        items = [("Auto (pick for me)", "__auto__")]
        items += [(name, name) for name in config.get("models", [])]
        super().__init__(items)


class SessionSwitchScreen(ListMenuScreen):
    TITLE = "SWITCH SESSION"

    def __init__(self, sessions):
        items = []
        for number, session in enumerate(sessions, 1):
            label = f"{number}. {session['name']} ({len(session['messages'])} messages)"
            items.append((label, number))
        super().__init__(items)


class InfoScreen(ModalScreen):
    """Read-only settings, status, help and theme screens."""

    BINDINGS = [Binding("escape", "close", "Close", priority=True)]

    def __init__(self, title, text):
        super().__init__()
        self.title_text = title
        self.body_text = text

    def compose(self):
        with Vertical(classes="palette wide"):
            yield Static(self.title_text, classes="palette-title")
            yield Static(self.body_text, classes="palette-list")
            yield Static("esc close", classes="hint")

    def action_close(self):
        self.dismiss(None)


class ConfirmScreen(ModalScreen):
    """Small y/n modal for safe actions."""

    BINDINGS = [Binding("escape", "cancel", "Cancel", priority=True)]

    def __init__(self, question):
        super().__init__()
        self.question = question

    def compose(self):
        with Vertical(classes="palette"):
            yield Static(self.question, classes="palette-title")
            yield Input(placeholder="y/N", id="confirm-input")
            yield Static("y = yes | n or enter = no", classes="hint")

    def on_mount(self):
        self.query_one("#confirm-input", Input).focus()

    @on(Input.Submitted, "#confirm-input")
    def _submit(self, event):
        self.dismiss(event.value.strip().lower() in ("y", "yes"))

    def action_cancel(self):
        self.dismiss(False)


class TextInputScreen(ModalScreen):
    """Small text modal for legacy terminal.ask_text calls."""

    BINDINGS = [Binding("escape", "cancel", "Cancel", priority=True)]

    def __init__(self, label):
        super().__init__()
        self.label = label

    def compose(self):
        with Vertical(classes="palette"):
            yield Static(self.label, classes="palette-title")
            yield Input(placeholder="Type answer...", id="text-input")
            yield Static("enter confirm | esc cancel", classes="hint")

    def on_mount(self):
        self.query_one("#text-input", Input).focus()

    @on(Input.Submitted, "#text-input")
    def _submit(self, event):
        self.dismiss(event.value)

    def action_cancel(self):
        self.dismiss("")


__all__ = [
    "CommandPaletteScreen",
    "ConfirmScreen",
    "InfoScreen",
    "ListMenuScreen",
    "ModelScreen",
    "SessionSwitchScreen",
    "TextInputScreen",
    "palette_items",
]
