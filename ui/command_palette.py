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
    Binding("escape", "back", "Back", priority=True),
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


# Category-first command menu. Keep existing command keys/behavior.
CATEGORIES = [
    ("Model", "model_cat", "Model and provider settings"),
    ("Session", "session_cat", "Chats and history"),
    ("MCP", "mcp_cat", "MCP servers and tools"),
    ("Files", "files_cat", "Folder and project files"),
    ("Agent & Safety", "agent_cat", "Agent, behavior and safety"),
    ("UI & Theme", "ui_cat", "Theme and display"),
    ("System", "system_cat", "Status, help and account"),
]

CATEGORY_ITEMS = {
    "model_cat": ["model"],
    "session_cat": ["new", "session"],
    "mcp_cat": ["mcp", "mcp_tools"],
    "files_cat": ["open_folder", "recent_folders"],
    "agent_cat": ["agent", "permission", "guardrail", "confirm_write",
                  "auto_fix", "auto_switch", "open_behavior",
                  "reload_behavior"],
    "ui_cat": ["theme", "thinking", "fast", "personality"],
    "system_cat": ["settings", "status", "update", "run_tests", "lint", "secrets",
                   "index", "memory", "export", "account", "reset_usage",
                   "help"],
}

CATEGORY_FOR_KEY = {}
for _cat, _keys in CATEGORY_ITEMS.items():
    for _k in _keys:
        CATEGORY_FOR_KEY[_k] = _cat

CATEGORY_NAME = {key: name for name, key, _desc in CATEGORIES}

# Extra menu-only entries (frontend only, no backend logic changes).
EXTRA_ITEMS = {
    "mcp_tools": ("MCP tools", "mcp_tools"),
}


def palette_items(data, agent=False, permission="ask", account="OFF"):
    """The command list with the current state written in every label."""
    data = data or {}
    items = [
        ("Switch model", "model"),
        ("Switch personality", "personality"),
        ("New session", "new"),
        ("Switch session", "session"),
        ("MCP servers", "mcp"),
        ("MCP tools", "mcp_tools"),
        ("Open settings", "settings"),
        ("View status", "status"),
        ("Check for updates", "update"),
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
    return items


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
    """Command Center: category-first navigation with back/breadcrumb."""

    BINDINGS = MOVE_BINDINGS

    def __init__(self, items=None, on_toggle=None, initial_key=None,
                 initial_category=None):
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
        self.level = "categories"  # categories | commands
        self.category_key = initial_category
        if self.category_key:
            self.level = "commands"
        elif self.initial_key and self.initial_key in CATEGORY_FOR_KEY:
            self.category_key = CATEGORY_FOR_KEY[self.initial_key]
            self.level = "commands"

    def compose(self):
        with Vertical(classes="palette wide command-center"):
            yield ClickRow("<- Back", id="menu-back", classes="cmd-btn secondary back-btn hidden",
                           on_click=self.action_back)
            yield Static("COMMAND CENTER", classes="palette-title")
            yield Static("Commands", id="menu-breadcrumb", classes="palette-sub")
            yield Input(
                placeholder="Search commands...",
                id="palette-search",
                classes="palette-search",
            )
            with Horizontal(classes="palette-body"):
                with VerticalScroll(id="palette-list", classes="palette-list"):
                    pass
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
            yield Static("up/down move | enter open | click item | esc back",
                         classes="hint")

    def on_mount(self):
        self._rebuild_rows()
        self.query_one("#palette-search", Input).focus()
        self._refresh_visible()
        if self.level == "commands" and self.initial_key:
            keys = [key for _label, key in self._visible]
            if self.initial_key in keys:
                self.index = keys.index(self.initial_key)
                self._paint_active()
        self._sync_chrome()
        self._show_detail()

    def _current_items(self):
        if self.level == "categories":
            return [(f"{name}", key, desc) for name, key, desc in CATEGORIES]
        # commands inside selected category
        wanted = set(CATEGORY_ITEMS.get(self.category_key, []))
        by_key = {key: label for label, key in self.items}
        out = []
        for key in CATEGORY_ITEMS.get(self.category_key, []):
            label = by_key.get(key)
            if label:
                out.append((label, key, ""))
        # include any matching items not in ordered list
        for label, key in self.items:
            if key in wanted and key not in {k for _, k, _ in out}:
                out.append((label, key, ""))
        return out

    def _rebuild_rows(self):
        container = self.query_one("#palette-list", VerticalScroll)
        for child in list(container.children):
            child.remove()
        self._rows = {}
        self._labels = {}
        for label, key, _desc in self._current_items():
            row = ClickRow(label, classes="cmd-row",
                           on_click=partial(self._click_row, key))
            self._rows[key] = row
            self._labels[key] = label
            container.mount(row)

    @property
    def filtered(self):
        query = self.search.lower().strip()
        items = [(label, key) for label, key, _desc in self._current_items()]
        if not query:
            return items
        if self.level == "categories":
            # search ALL commands globally from categories view
            return [(label, key) for label, key in self.items
                    if query in label.lower() or query in key.lower().replace("_", " ")]
        return [(label, key) for label, key in items
                if query in label.lower() or query in key.lower().replace("_", " ")]

    def _refresh_visible(self):
        visible = list(self.filtered)
        # when searching globally from categories, rows may not exist; rebuild as flat list
        query = self.search.lower().strip()
        if self.level == "categories" and query:
            self._show_search_results(visible)
            return
        visible_keys = {key for _label, key in visible}
        for key, row in self._rows.items():
            row.set_class(key not in visible_keys, "hidden")
        self._visible = visible
        self.index = min(self.index, max(0, len(visible) - 1))
        self._paint_active()

    def _show_search_results(self, visible):
        # Show global search results as temporary rows.
        container = self.query_one("#palette-list", VerticalScroll)
        for child in list(container.children):
            child.remove()
        self._rows = {}
        self._labels = {}
        for label, key in visible:
            row = ClickRow(label, classes="cmd-row",
                           on_click=partial(self._click_row, key))
            self._rows[key] = row
            self._labels[key] = label
            container.mount(row)
        self._visible = visible
        self.index = min(self.index, max(0, len(visible) - 1))
        self._paint_active()
        self._sync_chrome(searching=True)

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

    def _sync_chrome(self, searching=False):
        back = self.query_one("#menu-back", ClickRow)
        crumb = self.query_one("#menu-breadcrumb", Static)
        if self.level == "categories" and not searching:
            back.set_class(True, "hidden")
            crumb.update("Commands")
        elif self.level == "categories" and searching:
            back.set_class(False, "hidden")
            back.update("<- Back to categories")
            crumb.update("Commands > Search")
        else:
            back.set_class(False, "hidden")
            back.update("<- Back")
            name = CATEGORY_NAME.get(self.category_key, "Category")
            crumb.update(f"Commands > {name}")

    @on(Input.Changed, "#palette-search")
    def _filter(self, event):
        self.search = event.value
        self.index = 0
        if self.level == "categories" and not self.search.strip():
            self._rebuild_rows()
        self._refresh_visible()
        self._sync_chrome(searching=bool(self.search.strip()) and self.level == "categories")
        self._show_detail()

    @on(Input.Submitted, "#palette-search")
    def _submit(self, event):
        self.action_open()

    def _click_row(self, key):
        keys = [item_key for _label, item_key in self._visible]
        if key in keys:
            self.index = keys.index(key)
            self._paint_active()
            self._open_key(key)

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
        if self.level == "categories" and not self.search.strip():
            # category selected
            name = CATEGORY_NAME.get(key, key)
            desc = next((d for n, k, d in CATEGORIES if k == key), "")
            title.update(name)
            out = Text()
            out.append("CATEGORY\n", style=f"bold {getattr(self.app, 'theme_accent', '#7aa2f7')}")
            out.append(desc + "\n\n", style=getattr(self.app, "theme_text", "#c0caf5"))
            out.append("HOW TO USE\n", style=f"bold {getattr(self.app, 'theme_accent', '#7aa2f7')}")
            out.append("  1. Press Enter or click to open this category.\n", style=getattr(self.app, "theme_text", "#c0caf5"))
            out.append("  2. Press Esc or click Back to return here.\n", style=getattr(self.app, "theme_text", "#c0caf5"))
            body.update(out)
            self._primary_action = ("__open_category__", key)
            primary.set_class(False, "hidden")
            primary.update("Open category")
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
        if not self._primary_action:
            return
        if isinstance(self._primary_action, tuple) and self._primary_action[0] == "__open_category__":
            self._open_category(self._primary_action[1])
            return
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
        # return to category after panel closes
        category = self.category_key or CATEGORY_FOR_KEY.get(action_key)
        self.dismiss({"action": "open", "key": action_key, "category": category})

    def _run_key(self, key):
        if self.on_toggle is not None and key in TOGGLE_KEYS:
            updated = self.on_toggle(key)
            if updated:
                self._apply_items(updated)
                if self.level == "categories" and self.search.strip():
                    # refresh global search rows labels
                    self._refresh_visible()
                else:
                    self._refresh_visible()
                self._show_detail(key)
            return
        self._done = True
        category = self.category_key or CATEGORY_FOR_KEY.get(key)
        self.dismiss({"action": "open", "key": key, "category": category})

    def _apply_items(self, items):
        """Update labels after a toggle without rebuilding the rows."""
        self.items = list(items)
        by_key = {key: label for label, key in self.items}
        for key, row in list(self._rows.items()):
            label = by_key.get(key)
            if label and self._labels.get(key) != label:
                self._labels[key] = label
                row.update(label)

    def _open_category(self, category_key):
        self.category_key = category_key
        self.level = "commands"
        self.search = ""
        try:
            self.query_one("#palette-search", Input).value = ""
        except Exception:
            pass
        self.index = 0
        self._rebuild_rows()
        self._refresh_visible()
        self._sync_chrome()
        self._show_detail()

    def _open_key(self, key):
        if self.level == "categories" and not self.search.strip():
            self._open_category(key)
            return
        # if global search selected a command, remember its category for back-return
        if not self.category_key:
            self.category_key = CATEGORY_FOR_KEY.get(key)
        self._run_key(key)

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
        key = self._visible[self.index][1]
        self._open_key(key)

    def action_back(self):
        if self._done:
            return
        if self.level == "commands" or (self.level == "categories" and self.search.strip()):
            # back to categories
            self.level = "categories"
            self.category_key = None
            self.search = ""
            try:
                self.query_one("#palette-search", Input).value = ""
            except Exception:
                pass
            self.index = 0
            self._rebuild_rows()
            self._refresh_visible()
            self._sync_chrome()
            self._show_detail()
            return
        # top level: exit menu
        self._done = True
        self.dismiss(None)

    def action_close(self):
        # Esc = back one level only
        self.action_back()

class MenuScreen(ModalScreen):
    """Base for small menu panels with Back/Esc one-level behavior."""

    BINDINGS = [
        Binding("escape", "back", "Back", priority=True),
        Binding("up", "up", "Up", show=False, priority=True),
        Binding("down", "down", "Down", show=False, priority=True),
        Binding("enter", "open", "Open", show=False, priority=True),
    ]

    def action_back(self):
        # one level back; parent decides what "back" means
        if getattr(self, "_done", False):
            return
        self._done = True
        self.dismiss({"action": "back"})

    def action_close(self):
        self.action_back()


class ListMenuScreen(MenuScreen):
    """Generic clickable selector used for models, sessions and themes."""

    TITLE = "SELECT"

    def __init__(self, items, breadcrumb="Commands", on_back=None):
        super().__init__()
        self.items = list(items)
        self.breadcrumb = breadcrumb
        self.on_back = on_back
        self.search = ""
        self.index = 0
        self._done = False
        self._rows = []
        self._filtered_indices = []

    def compose(self):
        with Vertical(classes="palette wide"):
            yield ClickRow("<- Back", classes="cmd-btn secondary back-btn",
                           on_click=self.action_back)
            yield Static(self.TITLE, classes="palette-title")
            yield Static(self.breadcrumb, classes="palette-sub")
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
            yield Static("up/down move | enter open | click item | esc back",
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
        self.dismiss({"action": "select", "value": self.items[original][1]})


class ModelScreen(ListMenuScreen):
    TITLE = "SWITCH MODEL"

    def __init__(self, config, breadcrumb="Commands > Model > Switch model"):
        items = [("Auto (pick for me)", "__auto__")]
        items += [(name, name) for name in config.get("models", [])]
        super().__init__(items, breadcrumb=breadcrumb)


class SessionSwitchScreen(ListMenuScreen):
    TITLE = "SWITCH SESSION"

    def __init__(self, sessions, breadcrumb="Commands > Session > Switch session"):
        items = []
        for number, session in enumerate(sessions, 1):
            label = f"{number}. {session['name']} ({len(session['messages'])} messages)"
            items.append((label, number))
        super().__init__(items, breadcrumb=breadcrumb)


class InfoScreen(MenuScreen):
    """Read-only settings, status, help and MCP screens with click buttons."""

    def __init__(self, title, text, buttons=None, breadcrumb="Commands"):
        super().__init__()
        self.title_text = title
        self.body_text = text
        # button: (label, action_key_or_callable)
        self.buttons = list(buttons or [])
        self.breadcrumb = breadcrumb
        self._done = False

    def compose(self):
        with Vertical(classes="palette wide"):
            yield ClickRow("<- Back", classes="cmd-btn secondary back-btn",
                           on_click=self.action_back)
            yield Static(self.title_text, classes="palette-title")
            yield Static(self.breadcrumb, classes="palette-sub")
            with VerticalScroll(classes="info-scroll"):
                yield Static(self.body_text, id="info-body", classes="info-body")
            for label, action in self.buttons:
                yield ClickRow(label, classes="cmd-btn",
                               on_click=partial(self._run_button, action))
            yield ClickRow("Close menu  (exit)", classes="cmd-btn secondary",
                           on_click=self.action_exit)

    def _run_button(self, action):
        if self._done:
            return
        if callable(action):
            try:
                action()
            except Exception:
                pass
            return
        self._done = True
        self.dismiss({"action": "button", "value": action})

    def action_exit(self):
        if self._done:
            return
        self._done = True
        self.dismiss({"action": "exit"})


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
