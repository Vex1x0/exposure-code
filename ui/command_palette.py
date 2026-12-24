"""Command palette and small modal lists for the Textual UI."""
from functools import partial

from rich.style import Style
from rich.text import Text
from textual import on
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Input, Static

from ui.guides import guide_for

SELECTED = Style(color="#1a1b26", bgcolor="#7aa2f7", bold=True)

# These entries stay in the palette when clicked: the label shows the new state.
TOGGLE_KEYS = {"guardrail", "confirm_write", "auto_fix", "auto_switch",
               "agent", "permission"}

MOVE_BINDINGS = [
    Binding("escape", "close", "Close", priority=True),
    Binding("up", "up", "Up", show=False, priority=True),
    Binding("down", "down", "Down", show=False, priority=True),
    Binding("enter", "open", "Open", show=False, priority=True),
]


def _flag(value):
    return "ON" if value else "OFF"


class ClickRow(Static):
    """A one-line clickable control (command row, button, chip)."""

    def __init__(self, label="", on_click=None, **kwargs):
        super().__init__(label, **kwargs)
        self._on_click = on_click

    def on_click(self, event):
        event.stop()
        if self._on_click is not None:
            self._on_click()


def palette_items(data, agent=False, permission="ask", account="OFF"):
    """The Ctrl+P list with the current state written in every label."""
    data = data or {}
    return [
        ("Switch model", "model"),
        ("Switch personality", "personality"),
        ("New session", "new"),
        ("Switch session", "session"),
        ("MCP servers", "mcp"),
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


def _state_of(key, label):
    if key == "permission":
        return str(label).partition(":")[2].strip() or None
    if key in TOGGLE_KEYS:
        return "ON" if str(label).rstrip().endswith("ON") else "OFF"
    return None


def _detail_text(guide, state, accent, text_color, grey):
    """Build the plain-language context panel for one command."""
    out = Text()
    out.append("WHAT IT DOES\n", style=f"bold {accent}")
    out.append(str(guide.get("what") or "") + "\n\n", style=text_color)
    if state is not None:
        out.append(f"CURRENT STATE: {state}\n\n", style=f"bold {accent}")
    out.append("HOW TO USE\n", style=f"bold {accent}")
    for number, step in enumerate(guide.get("steps", ()), 1):
        out.append(f"  {number}. {step}\n", style=text_color)
    out.append("\n")
    examples = guide.get("examples") or ()
    if examples:
        out.append("EXAMPLES\n", style=f"bold {accent}")
        for example in examples:
            out.append(f"  - {example}\n", style=grey)
        out.append("\n")
    command = guide.get("command") or ""
    if command:
        out.append("COMMAND\n", style=f"bold {accent}")
        out.append(f"  {command}\n", style=text_color)
    out.rstrip()
    return out


class CommandPaletteScreen(ModalScreen):
    """Command Center: search, click a command, read its context, run it."""

    BINDINGS = MOVE_BINDINGS

    def __init__(self, items=None, on_toggle=None, initial_key=None):
        super().__init__()
        self.items = list(items or [])
        self.on_toggle = on_toggle
        self.initial_key = initial_key
        self.search = ""
        self.index = 0
        self._done = False
        self._rows = {}
        self._labels = {}
        self._visible = []
        self._detail_key = None
        self._primary_action = None

    def compose(self):
        with Vertical(classes="palette wide command-center"):
            yield Static("COMMAND CENTER", classes="palette-title")
            yield Static("Click a command to see what it does and how to use it.",
                         classes="palette-sub")
            yield Input(
                placeholder="Search commands...",
                id="palette-search",
                classes="palette-search",
            )
            with Horizontal(classes="palette-body"):
                with VerticalScroll(id="palette-list", classes="palette-list"):
                    for label, key in self.items:
                        row = ClickRow(
                            label,
                            classes="cmd-row",
                            on_click=partial(self._click_row, key),
                        )
                        self._rows[key] = row
                        self._labels[key] = label
                        yield row
                with Vertical(classes="detail-column"):
                    with VerticalScroll(id="palette-detail", classes="palette-detail"):
                        yield Static("", id="palette-detail-title", classes="detail-title")
                        yield Static("", id="palette-detail-body", classes="detail-body")
                    with Vertical(id="palette-actions", classes="detail-actions"):
                        yield ClickRow(
                            "", id="palette-primary", classes="cmd-btn",
                            on_click=self._run_primary)
                        yield ClickRow(
                            "Close  (Esc)", id="palette-secondary",
                            classes="cmd-btn secondary",
                            on_click=self.action_close)
            yield Static("up/down move | enter run | click a command | esc close",
                         classes="hint")

    def on_mount(self):
        self.query_one("#palette-search", Input).focus()
        self._refresh_visible()
        if self.initial_key:
            keys = [key for _label, key in self._visible]
            if self.initial_key in keys:
                self.index = keys.index(self.initial_key)
                self._paint_active()
        self._show_detail()

    @property
    def filtered(self):
        query = self.search.lower().strip()
        return [(label, key) for label, key in self.items
                if not query or query in label.lower()
                or query in key.lower().replace("_", " ")]

    def _refresh_visible(self):
        query = self.search.lower().strip()
        visible = []
        for label, key in self.filtered:
            visible.append((label, key))
        visible_keys = {key for _label, key in visible}
        for key, row in self._rows.items():
            row.set_class(key not in visible_keys, "hidden")
        self._visible = visible
        self.index = min(self.index, max(0, len(visible) - 1))
        self._paint_active()

    def _paint_active(self):
        active_key = None
        for position, (_label, key) in enumerate(self._visible):
            row = self._rows.get(key)
            if row is None:
                continue
            is_active = position == self.index
            row.set_class(is_active, "active")
            if is_active:
                active_key = key
        if active_key is not None:
            row = self._rows.get(active_key)
            try:
                row.scroll_visible(animate=False)
            except Exception:
                pass

    def _active_key(self):
        if not self._visible:
            return None
        return self._visible[self.index][1]

    @on(Input.Changed, "#palette-search")
    def _filter(self, event):
        self.search = event.value
        self.index = 0
        self._refresh_visible()
        self._show_detail()

    @on(Input.Submitted, "#palette-search")
    def _submit(self, event):
        self.action_open()

    def _click_row(self, key):
        keys = [item_key for _label, item_key in self._visible]
        if key in keys:
            self.index = keys.index(key)
            self._paint_active()
            self._show_detail(key)

    def _show_detail(self, key=None):
        key = key or self._active_key()
        self._detail_key = key
        title = self.query_one("#palette-detail-title", Static)
        body = self.query_one("#palette-detail-body", Static)
        primary = self.query_one("#palette-primary", ClickRow)
        if key is None:
            title.update("No command")
            body.update("Nothing matches your search. Try another word.")
            primary.set_class(True, "hidden")
            self._primary_action = None
            return
        accent = getattr(self.app, "theme_accent", "#7aa2f7")
        text_color = getattr(self.app, "theme_text", "#c0caf5")
        grey = getattr(self.app, "theme_grey", "#9aa5ce")
        guide = guide_for(key)
        label = self._labels.get(key, "")
        state = _state_of(key, label)
        title.update(guide.get("title", key))
        body.update(_detail_text(guide, state, accent, text_color, grey))
        text, action_key = self._detail_button(key, guide, state)
        self._primary_action = action_key
        primary.set_class(False, "hidden")
        primary.update(text)

    def _detail_button(self, key, guide, state):
        if key == "permission":
            return "Next permission mode", "__toggle__"
        if key in TOGGLE_KEYS:
            is_on = state == "ON"
            return f"Turn {'OFF' if is_on else 'ON'}", "__toggle__"
        return guide.get("action") or "Run command", key

    def _run_primary(self):
        if self._primary_action:
            self._run_action(self._primary_action)

    def _run_action(self, action_key):
        if action_key == "__close__":
            self.action_close()
            return
        if action_key == "__toggle__":
            key = self._detail_key or self._active_key()
            if key:
                self._run_key(key)
            return
        self._done = True
        self.dismiss(action_key)

    def _run_key(self, key):
        if self.on_toggle is not None and key in TOGGLE_KEYS:
            updated = self.on_toggle(key)
            if updated:
                self._apply_items(updated)
                self._refresh_visible()
                self._show_detail(key)
            return
        self._done = True
        self.dismiss(key)

    def _apply_items(self, items):
        """Update labels after a toggle without rebuilding the rows."""
        self.items = list(items)
        for label, key in self.items:
            if self._labels.get(key) == label:
                continue
            self._labels[key] = label
            row = self._rows.get(key)
            if row is not None:
                row.update(label)

    def action_up(self):
        self.index = max(0, self.index - 1)
        self._paint_active()
        self._show_detail()

    def action_down(self):
        self.index = min(max(0, len(self._visible) - 1), self.index + 1)
        self._paint_active()
        self._show_detail()

    def action_open(self):
        if self._done or not self._visible:
            return
        self._run_key(self._visible[self.index][1])

    def action_close(self):
        if self._done:
            return
        self._done = True
        self.dismiss(None)


class ListMenuScreen(ModalScreen):
    """Generic clickable selector used for models, sessions and themes."""

    TITLE = "SELECT"

    BINDINGS = MOVE_BINDINGS

    def __init__(self, items):
        super().__init__()
        self.items = list(items)
        self.search = ""
        self.index = 0
        self._done = False
        self._rows = []
        self._filtered_indices = []

    def compose(self):
        with Vertical(classes="palette wide"):
            yield Static(self.TITLE, classes="palette-title")
            yield Static("Click an item, or use arrow keys and Enter.",
                         classes="palette-sub")
            yield Input(
                placeholder="Type to filter...",
                id="list-search",
                classes="palette-search",
            )
            with VerticalScroll(id="list-items", classes="palette-list"):
                for position, (label, _value) in enumerate(self.items):
                    row = ClickRow(
                        label,
                        classes="cmd-row",
                        on_click=partial(self._click_row, position),
                    )
                    self._rows.append(row)
                    yield row
            yield Static("up/down move | enter open | click an item | esc close",
                         classes="hint")

    def on_mount(self):
        self.query_one("#list-search", Input).focus()
        self._refresh_visible()

    @property
    def filtered(self):
        query = self.search.lower().strip()
        if not query:
            return list(self.items)
        return [item for item in self.items if query in item[0].lower()]

    def _refresh_visible(self):
        query = self.search.lower().strip()
        if query:
            indices = [position for position, (label, _value) in enumerate(self.items)
                       if query in label.lower()]
        else:
            indices = list(range(len(self.items)))
        self._filtered_indices = indices
        self.index = min(self.index, max(0, len(indices) - 1))
        visible = set(indices)
        for position, row in enumerate(self._rows):
            row.set_class(position not in visible, "hidden")
        self._paint_active()

    def _paint_active(self):
        active_row = None
        for position, original in enumerate(self._filtered_indices):
            row = self._rows[original]
            is_active = position == self.index
            row.set_class(is_active, "active")
            if is_active:
                active_row = row
        if active_row is not None:
            try:
                active_row.scroll_visible(animate=False)
            except Exception:
                pass

    def _click_row(self, original):
        if original not in self._filtered_indices:
            return
        self.index = self._filtered_indices.index(original)
        self._paint_active()
        self.action_open()

    @on(Input.Changed, "#list-search")
    def _filter(self, event):
        self.search = event.value
        self.index = 0
        self._refresh_visible()

    @on(Input.Submitted, "#list-search")
    def _submit(self, event):
        self.action_open()

    def render_list(self):
        self._refresh_visible()

    def action_up(self):
        self.index = max(0, self.index - 1)
        self._paint_active()

    def action_down(self):
        self.index = min(max(0, len(self._filtered_indices) - 1), self.index + 1)
        self._paint_active()

    def action_open(self):
        if self._done or not self._filtered_indices:
            return
        original = self._filtered_indices[self.index]
        self._done = True
        self.dismiss(self.items[original][1])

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
    """Read-only settings, status, help and MCP screens with click buttons."""

    BINDINGS = [Binding("escape", "close", "Close", priority=True)]

    def __init__(self, title, text, buttons=None):
        super().__init__()
        self.title_text = title
        self.body_text = text
        self.buttons = list(buttons or [])

    def compose(self):
        with Vertical(classes="palette wide"):
            yield Static(self.title_text, classes="palette-title")
            with VerticalScroll(classes="info-scroll"):
                yield Static(self.body_text, id="info-body", classes="info-body")
            for label, callback in self.buttons:
                yield ClickRow(label, classes="cmd-btn", on_click=callback)
            yield ClickRow("Close  (Esc)", classes="cmd-btn secondary",
                           on_click=self.action_close)

    def action_close(self):
        self.dismiss(None)


class ConfirmScreen(ModalScreen):
    """Small yes/no modal for safe actions."""

    BINDINGS = [Binding("escape", "cancel", "Cancel", priority=True)]

    def __init__(self, question):
        super().__init__()
        self.question = question

    def compose(self):
        with Vertical(classes="palette"):
            yield Static(self.question, classes="palette-title")
            yield Input(placeholder="y/N", id="confirm-input")
            with Horizontal(classes="button-row"):
                yield ClickRow("Yes  (y)", classes="cmd-btn",
                               on_click=partial(self.dismiss, True))
                yield ClickRow("No  (n)", classes="cmd-btn secondary",
                               on_click=partial(self.dismiss, False))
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
            with Horizontal(classes="button-row"):
                yield ClickRow("OK  (Enter)", classes="cmd-btn",
                               on_click=self._confirm)
                yield ClickRow("Cancel  (Esc)", classes="cmd-btn secondary",
                               on_click=self.action_cancel)
            yield Static("enter confirm | esc cancel", classes="hint")

    def on_mount(self):
        self.query_one("#text-input", Input).focus()

    def _confirm(self):
        value = self.query_one("#text-input", Input).value
        self.dismiss(value)

    @on(Input.Submitted, "#text-input")
    def _submit(self, event):
        self.dismiss(event.value)

    def action_cancel(self):
        self.dismiss("")


__all__ = [
    "ClickRow",
    "CommandPaletteScreen",
    "ConfirmScreen",
    "InfoScreen",
    "ListMenuScreen",
    "ModelScreen",
    "SessionSwitchScreen",
    "TextInputScreen",
    "palette_items",
]
