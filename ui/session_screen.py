"""Screen 3: SESSION - chat on the left, info on the right."""
import os
import re
import time
from functools import partial

from rich.text import Text
from textual import on
from textual.actions import SkipAction
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.geometry import Offset
from textual.screen import Screen
from textual.selection import SELECT_ALL, Selection
from textual.widgets import Input, RichLog, Static

from core import behavior, mcp, memory, personality, save_config
from providers import common
from ui import clipboard, command_palette, terminal
from ui.command_palette import ClickRow, ConfirmScreen, TextInputScreen

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
SPINNER = "|/-\\"
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")


def image_path(text):
    """A pasted/dragged image file path, or None. Drag usually pastes a path."""
    clean = str(text or "").strip().strip("\"'")
    if clean.lower().startswith("file://"):
        clean = clean[7:]
    clean = os.path.expanduser(clean)
    if clean.lower().endswith(IMAGE_EXT) and os.path.isfile(clean):
        return clean
    return None

SPINNER_BRAILLE = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


class SlashMenu(Static):
    """Slash command list that also supports a mouse click."""

    def on_click(self, event):
        event.stop()
        self.screen.slash_click(event.y)

SLASH_COMMANDS = [
    ("/help", "show all commands"),
    ("/mcp", "MCP servers and tools"),
    ("/model", "switch model"),
    ("/new", "start a new session"),
    ("/sessions", "list sessions"),
    ("/switch", "switch session"),
    ("/read", "read a file"),
    ("/edit", "AI edits a file"),
    ("/create", "AI creates a file"),
    ("/run", "run a command"),
    ("/list", "list project files"),
    ("/clear", "clear chat memory"),
    ("/undo", "restore the last edit"),
    ("/rollback", "restore several edits"),
    ("/index", "codebase index"),
    ("/secrets", "scan for keys"),
    ("/git", "git in the workspace"),
    ("/test", "run project tests"),
    ("/permission", "ask / read / full"),
    ("/sandbox", "sandbox limits"),
    ("/remember", "save a project fact"),
    ("/memory", "show project memory"),
    ("/route", "show model choice"),
    ("/tokens", "context usage"),
    ("/image", "send an image file"),
    ("/screenshot", "capture the screen"),
    ("/lint", "check code issues"),
    ("/structure", "list symbols"),
    ("/format", "clean whitespace"),
    ("/diff", "show git diff"),
    ("/config", "config settings"),
    ("/export", "export a session"),
    ("/import", "import a session"),
    ("/account", "account features (OFF)"),
    ("/exit", "quit"),
]


def plain(text):
    """Strip old terminal color codes from saved output."""
    return ANSI_RE.sub("", str(text))


def short_number(value):
    """12000 -> 12k, 128000 -> 128k, 999 -> 999."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return "0"
    if number < 1000:
        return str(number)
    thousands = number / 1000
    if thousands >= 10 or float(thousands).is_integer():
        return f"{thousands:.0f}k"
    return f"{thousands:.1f}k"


class ChatLog(RichLog):
    """Chat log with its own precise mouse selection.

    Textual's default selection can turn a drag into SELECT_ALL (the whole
    chat). Here a drag keeps the exact start and end position, so a copy is
    only the highlighted words.
    """

    ALLOW_SELECT = False
    BINDINGS = [Binding("escape", "clear_selection", "Clear selection",
                        show=False)]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._drag_anchor = None
        self._drag_head = None

    def get_selection(self, selection):
        # SELECT_ALL, or a selection with an open end, is the framework's
        # "whole widget" selection. The chat never uses it: a copy must
        # always be the highlighted part only.
        if (selection is SELECT_ALL or selection.start is None
                or selection.end is None):
            return None
        text = "\n".join(strip.text for strip in self.lines)
        return selection.extract(text), "\n"

    def _location(self, event, clamp=False):
        """Mouse position -> (column, line) in the stored chat text."""
        y = event.y + int(self.scroll_offset.y)
        x = event.x + int(self.scroll_offset.x)
        if y < 0 or y >= len(self.lines):
            return None
        text = self.lines[y].text
        if not text.strip():
            return None
        if x < 0:
            x = 0
        if x > len(text):
            if not clamp:
                return None
            x = len(text)
        return Offset(x, y)

    def on_mouse_down(self, event):
        if event.button != 1:
            return
        location = self._location(event)
        if location is None:  # a click on empty space clears the selection
            self.clear_selection()
            return
        existing = self.screen.selections.get(self)
        if event.shift and existing is not None and existing.start is not None:
            # Shift+drag extends the current selection instead of restarting.
            self._drag_anchor = existing.start
        else:
            self._drag_anchor = location
            self.screen.clear_selection()
        self._drag_head = location
        self._apply_selection()

    def on_mouse_move(self, event):
        if self._drag_anchor is None:
            return
        if event.button != 1:
            # The button was released outside this widget: stop extending.
            self.end_drag()
            return
        location = self._location(event, clamp=True)
        if location is None:
            return
        self._drag_head = location
        self._apply_selection()

    def _apply_selection(self):
        if self._drag_anchor is None or self._drag_head is None:
            return
        if self._drag_anchor == self._drag_head:
            self.screen.clear_selection()
            return
        self.screen.selections = {
            self: Selection.from_offsets(self._drag_anchor, self._drag_head)
        }

    def on_mouse_up(self, event):
        self.end_drag()

    def end_drag(self):
        """Mouse up keeps the highlight; it only ends the drag state."""
        self._drag_anchor = None
        self._drag_head = None

    def action_clear_selection(self):
        self.clear_selection()

    def clear_selection(self):
        self.end_drag()
        try:
            self.screen.clear_selection()
        except Exception:
            pass


class TabName(Static):
    """Clickable tab label. Clicking it switches to that session."""

    def __init__(self, session_file, name):
        super().__init__("")
        self.session_file = session_file
        self.full_name = name
        self.tooltip = name
        self.add_class("tab-name")

    def on_click(self, event):
        event.stop()
        if getattr(event, "chain", 1) >= 2:
            self.screen.rename_tab(self.session_file)
        else:
            self.screen.activate_tab(self.session_file)


class TabClose(Static):
    """The small x on a tab. It closes the tab, never the session file."""

    def __init__(self, session_file):
        super().__init__("x")
        self.session_file = session_file
        self.tooltip = "Close tab (session file is kept)"
        self.add_class("tab-close")

    def on_click(self, event):
        event.stop()
        self.screen.request_close_tab(self.session_file)


class SessionTab(Horizontal):
    """One tab: [name x]."""

    def __init__(self, session):
        super().__init__(classes="session-tab")
        self.session_file = session["file"]
        self.full_name = str(session.get("name") or self.session_file)
        self.name_widget = TabName(self.session_file, self.full_name)
        self.close_widget = TabClose(self.session_file)

    def compose(self):
        yield self.name_widget
        yield self.close_widget


class TabAdd(Static):
    """The + button: open a new session tab."""

    def __init__(self):
        super().__init__("+", classes="tab-add")
        self.tooltip = "New session"

    def on_click(self, event):
        event.stop()
        self.screen.new_tab()


class SlashInput(Input):
    """Input with the slash menu, long-paste blocks and image paste."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.paste_blocks = []   # {marker, text, lines}
        self.image_blocks = []   # {marker, path}

    @staticmethod
    def is_long_paste(text):
        """More than 5 lines or 500 characters is shown collapsed."""
        text = str(text or "")
        return len(text) > 500 or len(text.splitlines()) > 5

    def _insert_text(self, text):
        start, end = self.selection
        if start != end:
            self.replace(text, start, end)
        else:
            self.insert_text_at_cursor(text)

    def insert_paste(self, text):
        """Insert pasted text, collapsed when it is long."""
        text = str(text or "")
        if not text:
            return
        dragged_image = image_path(text)
        if dragged_image:  # drag and drop of an image file
            self.insert_image(dragged_image)
            return
        if self.is_long_paste(text):
            lines = max(1, len(text.splitlines()))
            marker = f"[Pasted {lines} line{'s' if lines != 1 else ''}]"
            self.paste_blocks.append({"marker": marker, "text": text,
                                      "lines": lines})
            self._insert_text(marker)
        else:
            self._insert_text(" ".join(text.splitlines()))

    def insert_image(self, path):
        """Show a small marker; the real image path is kept for sending."""
        marker = "[Image pasted]"
        self.image_blocks.append({"marker": marker, "path": str(path)})
        self._insert_text(marker)

    def expand_last_paste(self):
        """Replace the newest paste marker with its full text."""
        for block in reversed(self.paste_blocks):
            if block["marker"] in self.value:
                position = self.cursor_position
                self.value = self.value.replace(block["marker"],
                                                block["text"], 1)
                self.cursor_position = min(len(self.value),
                                           position + len(block["text"]))
                self.paste_blocks.remove(block)
                return True
        return False

    def remove_last_paste(self):
        """Delete the newest paste marker (and its stored text)."""
        for block in reversed(self.paste_blocks):
            if block["marker"] in self.value:
                self.value = self.value.replace(block["marker"], "", 1)
                self.paste_blocks.remove(block)
                return True
        return False

    def consume(self, value):
        """Expand paste markers in value. Returns (text, image paths)."""
        text = str(value)
        for block in self.paste_blocks:
            if block["marker"] in text:
                text = text.replace(block["marker"], block["text"], 1)
        images = []
        for block in self.image_blocks:
            if block["marker"] in text:
                text = text.replace(block["marker"], "", 1)
                images.append(block["path"])
        self.paste_blocks.clear()
        self.image_blocks.clear()
        return text.strip(), images

    def _on_paste(self, event):
        """Keep the whole pasted text (Input normally keeps one line only)."""
        if event.text:
            self.insert_paste(event.text)
        event.stop()

    async def _on_key(self, event):
        screen = self.screen
        if getattr(screen, "slash_visible", False) and event.key in (
                "up", "down", "enter", "tab", "escape"):
            screen.handle_slash_key(event.key)
            event.stop()
            event.prevent_default()
            return
        if event.key == "ctrl+v" and clipboard.supported():
            event.stop()
            event.prevent_default()
            screen.paste_clipboard(self)
            return
        await super()._on_key(event)

    def on_mouse_down(self, event):
        """Right click: copy a selection, else paste at the cursor."""
        if event.button != 3:
            return
        event.stop()
        if self.screen.copy_selection():
            return
        self.screen.paste_clipboard(self)


class SessionScreen(Screen):
    """Chat view with a session sidebar and a full-width input."""

    BINDINGS = [
        Binding("ctrl+tab", "next_tab", "Next tab", show=False, priority=True),
        Binding("ctrl+shift+tab", "prev_tab", "Previous tab", show=False,
                priority=True),
        Binding("ctrl+o", "expand_paste", "Expand paste", show=False),
        Binding("ctrl+shift+o", "remove_paste", "Delete paste", show=False),
        Binding("ctrl+m,alt+m", "toggle_mouse_mode", "Mouse mode",
                show=False, priority=True),
        Binding("ctrl+b", "toggle_sidebar", "Toggle sidebar", show=False),
        Binding("escape", "escape", "Escape / interrupt", show=False),
    ]

    def __init__(self, initial=None):
        super().__init__()
        self.initial = initial
        self.thinking = False
        self._spinner_index = 0
        self._spinner_timer = None
        self._marquee_timer = None
        self._status_label = "THINKING..."
        self._status_started = None
        self._stream_mode = False
        self._side_cache = {}
        self._side_color = None
        self._usage_sig = None
        self._usage_obj = None
        self._usage_shown = None
        self._side_expanded = {"context": True, "token-usage": True,
                               "models": True, "ai": False,
                               "indexing": False, "lsp": False,
                               "memory": False}
        self._sidebar_hidden = False
        self._sidebar_hidden_applied = None
        self._frames = SPINNER_BRAILLE if getattr(terminal, "UNICODE", True) else SPINNER
        self.slash_visible = False
        self.slash_index = 0
        self.slash_filter = ""
        self.tabs = []              # session files, left to right
        self.tab_widgets = {}       # session file -> SessionTab
        self._shown_active = None
        self._marquee_offset = 0
        self.mouse_mode = "app"     # app selection | terminal native
        self._terminal_timer = None
        self.TERMINAL_MOUSE_SECONDS = 15

    def compose(self):
        with Horizontal(classes="tab-bar"):
            yield Horizontal(id="tab-list", classes="tab-list")
            yield TabAdd()

        with Horizontal(classes="session-main"):
            with Vertical(classes="chat-column"):
                with Vertical(id="chat-pane", classes="chat-pane"):
                    yield ChatLog(
                        id="chat-log",
                        classes="chat-log",
                        wrap=True,
                        highlight=False,
                        markup=False,
                        min_width=20,
                    )
                    yield Static("", id="thinking", classes="thinking")

                    with Vertical(classes="slash-wrap hidden", id="slash-wrap"):
                        yield SlashMenu("", id="slash-menu", classes="slash-menu")

                    with Horizontal(classes="input-row"):
                        yield Static("", classes="input-accent")
                        yield SlashInput(
                            placeholder="Ask anything...  (/ for commands)",
                            id="session-input",
                            classes="session-input",
                        )

                    with Horizontal(classes="input-status"):
                        yield Static("", id="status-left", classes="status-left")
                        yield Static("", id="status-right", classes="status-right")

                    yield Static("", id="status-hint", classes="status-hint")

            with Vertical(classes="sidebar"):
                # Chat title.
                yield Static("Chat", classes="side-title")
                yield Static("", id="side-session", classes="side-value")

                # ▼ Context (tokens / percent / spent).
                yield ClickRow("▼ Context", id="sec-context",
                               classes="side-section",
                               on_click=lambda: self._toggle_section("context"))
                yield Static(id="side-context", classes="side-content")

                # ▼ Token usage (real tracked data only, "-" when unknown).
                yield ClickRow("▼ Token Usage", id="sec-token-usage",
                               classes="side-section",
                               on_click=lambda: self._toggle_section(
                                   "token-usage"))
                yield Static(id="side-token-usage", classes="side-content")

                # ▼ Models grouped by provider (steps = times used this session).
                yield ClickRow("▼ Models", id="sec-models",
                               classes="side-section",
                               on_click=lambda: self._toggle_section("models"))
                yield Static(id="side-models", classes="side-content")

                # Code Indexing (not built in Alpha) - collapsed by default.
                yield ClickRow("▼ Code Indexing", id="sec-indexing",
                               classes="side-section",
                               on_click=lambda: self._toggle_section(
                                   "indexing"))
                yield Static("• Disabled", id="side-indexing",
                             classes="side-content side-dim")

                # LSP (not built in Alpha) - collapsed by default.
                yield ClickRow("▼ LSP", id="sec-lsp", classes="side-section",
                               on_click=lambda: self._toggle_section("lsp"))
                yield Static("• Disabled", id="side-lsp",
                             classes="side-content side-dim")

                # Memory (not built in Alpha) - collapsed by default.
                yield ClickRow("▼ Memory", id="sec-memory",
                               classes="side-section",
                               on_click=lambda: self._toggle_section(
                                   "memory"))
                yield Static("• Disabled", id="side-memory",
                             classes="side-content side-dim")

                # ▼ AI (existing Exposure data) - collapsed by default.
                yield ClickRow("▼ AI", id="sec-ai", classes="side-section",
                               on_click=lambda: self._toggle_section("ai"))
                yield Static(id="side-ai", classes="side-content")

                # Project path (truncated) and version.
                yield Static("", id="side-project", classes="side-value")
                yield Static("• Exposure Code Alpha 1.3", classes="side-value")

        with Horizontal(classes="footer"):
            yield Static(self.app.footer_text, classes="footer-left")
            yield Static("", id="footer-mode", classes="footer-mode")
            yield ClickRow(
                "Commands  ctrl+p",
                id="footer-commands",
                classes="footer-right footer-link",
                on_click=self.app.action_commands,
            )

    async def _watch_selections(self, old_selections, selections):
        """Only the conversation and the input may ever be highlighted."""
        try:
            allowed = {self.query_one("#chat-log", ChatLog),
                       self.query_one("#session-input", SlashInput)}
        except Exception:
            await super()._watch_selections(old_selections, selections)
            return
        filtered = {widget: selection
                    for widget, selection in selections.items()
                    if widget in allowed}
        if filtered != selections:
            self.selections = filtered  # drop sidebar, tabs, footer
            return
        await super()._watch_selections(old_selections, filtered)

    def on_mount(self):
        self.restore_tabs()
        self.load_history()
        self._load_side_state()
        self.refresh_sidebar()
        self.refresh_workspace()
        self.refresh_mode()
        # Selection is for the conversation and the input, not the chrome.
        for widget in self.query(".sidebar Static, .footer Static, .tab-bar Static"):
            try:
                widget.ALLOW_SELECT = False
            except Exception:
                pass
        self.query_one("#session-input", Input).focus()
        self.refresh_input_status()
        self.refresh_input_accent()
        if self.initial:
            self.call_later(self.app.send_message, self.initial)

    def on_resize(self, event):
        """Re-apply small-terminal sidebar auto-hide when the window changes."""
        self._apply_small_terminal_hide()
        self.refresh_input_status()

    def action_toggle_sidebar(self):
        """Ctrl+B: show/hide the sidebar."""
        try:
            sidebar = self.query_one(".sidebar")
            hidden = sidebar.styles.display == "none"
            sidebar.styles.display = "none" if not hidden else "block"
            self._sidebar_hidden = not hidden
            self._save_side_state()
        except Exception:
            pass

    def action_escape(self):
        """Esc: interrupt AI when thinking, clear input when idle with text,
        or navigate back / exit when idle and empty."""
        if self.thinking or self._stream_mode or self.app.busy:
            self.app.action_interrupt()
            return
        # Let Esc clear an active chat selection (default behavior).
        if self.selections:
            return
        try:
            field = self.query_one("#session-input", Input)
        except Exception:
            field = None
        value = str(getattr(field, "value", "") or "")
        if value:
            field.value = ""
            try:
                field.cursor_position = 0
            except Exception:
                pass
            self.add_status("Input cleared.")
            self.refresh_input_status()
            return
        # Idle and empty: back one level, then exit.
        if len(self.app.screen_stack) > 1:
            self.app.pop_screen()
        else:
            self.app.exit()

    def refresh_input_status(self):
        """Kilo-style status line under the input field.

        Left: Code · [mode] · [model] ([free/paid]) [provider] · thinking
        Right: ctrl+t variants   [context %]   ctrl+p commands
        """
        app = self.app
        config = app.state["config"]
        provider = str(config.get("provider", "")).upper()
        provider_name = {"GROQ": "Groq", "CLOUDFLARE": "Cloudflare",
                         "OPENROUTER": "OpenRouter"}.get(provider, "Auto")
        model = str(app.model_used or "?")
        if model.endswith(":free"):
            model = model[:-5]
        paid = "(paid)" if ":paid" in str(app.model_used or "") else "(free)"
        mode = "auto" if not app.manual_model else "manual"
        thinking = " · thinking" if (app.busy or self.thinking or
                                     self._stream_mode) else ""
        left = (f"Code · {mode} · {terminal.cut(model, 26)} {paid} "
                f"{provider_name}{thinking}")

        usage = memory.load_usage()
        used_by_provider = usage.get("providers", {})
        total = 0
        for record in used_by_provider.values():
            total += int(record.get("input", 0) or 0)
            total += int(record.get("output", 0) or 0)
        context_limit = config.get("context_limit", 128000)
        try:
            pct = min(100, int(round(total / float(context_limit) * 100)))
        except (TypeError, ValueError, ZeroDivisionError):
            pct = 0
        width = app.size.width if app.size else 0
        small = bool(width and width < 110)
        if small:
            right = f"[context %] ({pct}%)   ctrl+p commands"
        else:
            right = f"ctrl+t variants   [context %] ({pct}%)   ctrl+p commands"
        try:
            self.query_one("#status-left", Static).update(left)
            self.query_one("#status-right", Static).update(right)
        except Exception:
            pass

    def refresh_input_accent(self):
        """Paint the left input accent bar in the current theme color."""
        accent = getattr(self.app, "theme_accent", "#7aa2f7")
        try:
            self.query_one(".input-accent", Static).styles.border_left = (
                f"thick solid {accent}")
        except Exception:
            pass

    def show_esc_hint(self, show):
        """Show the "esc interrupt" hint only while the AI is thinking."""
        try:
            hint = self.query_one("#status-hint", Static)
        except Exception:
            return
        if show:
            hint.update("esc to interrupt")
        else:
            hint.update("")

    def load_history(self):
        log = self.query_one("#chat-log", RichLog)
        log.clear()
        for message in self.app.state["history"]:
            self.add_message(message.get("role", ""), message.get("content", ""))
        self.sync_tabs()

    def add_message(self, role, text):
        role_text = str(role or "system").upper()
        accent = getattr(self.app, "theme_accent", "#7aa2f7")
        text_color = getattr(self.app, "theme_text", "#c0caf5")
        grey = getattr(self.app, "theme_grey", "#9aa5ce")
        if role_text == "YOU":
            label_style = f"bold {accent}"
        elif role_text == "EXPOSURE":
            label_style = f"bold {text_color}"
        else:
            label_style = f"bold {grey}"
        label = Text(role_text + "\n", style=label_style)
        body = Text(plain(text), style=grey)
        self.query_one("#chat-log", RichLog).write(Text.assemble(label, body, "\n"))

    def add_status(self, text):
        text = plain(text).strip()
        if text:
            accent = getattr(self.app, "theme_accent", "#7aa2f7")
            text_color = getattr(self.app, "theme_text", "#c0caf5")
            style = accent if text.startswith(("PLAN", "READ", "EDIT",
                                               "TEST", "DONE", "LOOP",
                                               "AUTO FIX", "INDEX", "LINT",
                                               "STRUCTURE", "DIFF")) \
                else text_color
            self.query_one("#chat-log", RichLog).write(Text(text, style=style))

    def add_step(self, name, detail=""):
        """One checklist line in agent mode."""
        mark = "[x]" if name == "DONE" else "[>]"
        line = f"{mark} {name}" + (f"  {detail}" if detail else "")
        accent = getattr(self.app, "theme_accent", "#7aa2f7")
        text_color = getattr(self.app, "theme_text", "#c0caf5")
        self.query_one("#chat-log", RichLog).write(
            Text(line, style=f"bold {accent}" if name in ("PLAN", "DONE")
                 else text_color))

    def start_thinking(self, label="THINKING..."):
        """Start the spinner once; later calls only change the task text."""
        if label:
            self._status_label = str(label)
        if self.thinking:
            # The line may have been in stream mode, or the timer may have
            # been stopped: always make sure the animation is running.
            if self._spinner_timer is None:
                if self._status_started is None:
                    self._status_started = time.monotonic()
                self._tick_spinner()
            return
        self.thinking = True
        self._spinner_index = 0
        self._status_label = str(label or "THINKING...")
        self._status_started = time.monotonic()
        if self._spinner_timer is not None:
            self._spinner_timer.stop()
        self._tick_spinner()
        self.show_esc_hint(True)
        self.refresh_input_status()

    def set_status(self, label):
        """Change the task line (READING, EDITING, RUNNING...) and keep going."""
        self._stream_mode = False  # a real task wins over old stream text
        self.start_thinking(label or "WORKING...")
        self._render_status()

    def _render_status(self):
        if not self.thinking or self._stream_mode:
            return
        frame = self._frames[self._spinner_index % len(self._frames)]
        elapsed = int(time.monotonic()
                      - (self._status_started or time.monotonic()))
        label = self._status_label or "WORKING..."
        self.query_one("#thinking", Static).update(
            f"{frame} {label}  {elapsed}s")

    def _tick_spinner(self):
        if not self.thinking:
            return
        self._spinner_index += 1
        if not self._stream_mode:
            self._render_status()
        # Keep the timer alive even while streamed text is shown, so the
        # status comes back immediately after the stream.
        self._spinner_timer = self.set_timer(0.12, self._tick_spinner)

    def stop_thinking(self):
        self.thinking = False
        self._stream_mode = False
        self._status_started = None
        if self._spinner_timer is not None:
            self._spinner_timer.stop()
            self._spinner_timer = None
        try:
            self.query_one("#thinking", Static).update("")
        except Exception:
            pass
        self.show_esc_hint(False)
        self.refresh_input_status()

    def show_stream(self, text):
        """Show the answer arriving piece by piece in the thinking line."""
        self._stream_mode = True
        try:
            self.query_one("#thinking", Static).update(plain(text)[-2000:])
        except Exception:
            pass

    def clear_stream(self):
        """The answer is in the chat now: end the stream and its spinner.

        The next tool action starts a fresh status line, so a long read or
        edit still shows a moving animation.
        """
        self._stream_mode = False
        self.stop_thinking()

    def refresh_sidebar(self):
        """Rebuild the Kilo-style sidebar from real tracked data only."""
        config = self.app.state["config"]
        context_limit = config.get("context_limit", 128000)
        usage = memory.load_usage()
        used_by_provider = usage.get("providers", {})
        total_tokens = 0
        for record in used_by_provider.values():
            total_tokens += int(record.get("input", 0) or 0)
            total_tokens += int(record.get("output", 0) or 0)
        try:
            percent = min(100, int(round(
                total_tokens / float(context_limit) * 100)))
        except (TypeError, ValueError, ZeroDivisionError):
            percent = 0

        self._set("#side-session", memory.session_name() or "Chat")
        self._set("#side-project", terminal.cut(terminal.project_path(), 30))

        self._set("#side-context", self._build_context(total_tokens, percent))
        self._set("#side-token-usage",
                  self._build_token_usage(used_by_provider))
        self._set("#side-models", self._build_models(used_by_provider))
        self._set("#side-ai", self._build_ai())

        self._refresh_section_headers()
        self._apply_small_terminal_hide()

        # Show/hide collapsible section content.
        for section, content_selector in (("context", "#side-context"),
                                          ("token-usage", "#side-token-usage"),
                                          ("models", "#side-models"),
                                          ("indexing", "#side-indexing"),
                                          ("lsp", "#side-lsp"),
                                          ("memory", "#side-memory"),
                                          ("ai", "#side-ai")):
            try:
                self.query_one(content_selector, Static).styles.display = \
                    "block" if self._side_expanded.get(section, True) \
                    else "none"
            except Exception:
                pass

        text_color = getattr(self.app, "theme_text", "#c0caf5")
        if self._side_color != text_color:
            self._side_color = text_color
            for selector in ("#side-context", "#side-token-usage",
                             "#side-models", "#side-indexing", "#side-lsp",
                             "#side-memory", "#side-ai"):
                try:
                    self.query_one(selector, Static).styles.color = text_color
                except Exception:
                    pass

    def _set(self, selector, value):
        """Update one sidebar Static only when its value actually changes."""
        key = str(value)
        if self._side_cache.get(selector) == key:
            return
        self._side_cache[selector] = key
        try:
            self.query_one(selector, Static).update(value)
        except Exception:
            pass

    def _toggle_section(self, section):
        """Collapse or expand one ▼ sidebar section."""
        self._side_expanded[section] = not self._side_expanded.get(section,
                                                                   True)
        self._save_side_state()
        self.refresh_sidebar()

    def _load_side_state(self):
        """Remember sidebar show/hide and collapsed sections across starts."""
        try:
            config = self.app.state["config"]
            hidden = config.get("sidebar_hidden")
            if isinstance(hidden, bool):
                self._sidebar_hidden = hidden
            sections = config.get("sidebar_sections")
            if isinstance(sections, dict):
                for key in self._side_expanded:
                    if key in sections and isinstance(sections[key], bool):
                        self._side_expanded[key] = sections[key]
        except Exception:
            pass

    def _save_side_state(self):
        """Persist sidebar show/hide and collapsed sections to config.json."""
        try:
            config = self.app.state["config"]
            config["sidebar_hidden"] = self._sidebar_hidden
            config["sidebar_sections"] = dict(self._side_expanded)
            save_config(self.app.state["config"])
        except Exception:
            pass

    SECTION_LABELS = {"context": "Context", "token-usage": "Token Usage",
                      "models": "Models", "indexing": "Code Indexing",
                      "lsp": "LSP", "memory": "Memory", "ai": "AI"}

    def _refresh_section_headers(self):
        """Show ▼ for expanded, ▶ for collapsed section headers."""
        for section, selector in (("context", "#sec-context"),
                                  ("token-usage", "#sec-token-usage"),
                                  ("models", "#sec-models"),
                                  ("indexing", "#sec-indexing"),
                                  ("lsp", "#sec-lsp"),
                                  ("memory", "#sec-memory"),
                                  ("ai", "#sec-ai")):
            mark = "▼" if self._side_expanded.get(section, True) else "▶"
            label = self.SECTION_LABELS.get(section, section.title())
            try:
                self.query_one(selector, ClickRow).update(mark + " " + label)
            except Exception:
                pass

    def _apply_small_terminal_hide(self):
        """Auto-hide the sidebar under 100 columns; respect the remembered
        show/hide setting on larger terminals."""
        try:
            width = self.app.size.width
        except Exception:
            width = None
        if width and width < 100:
            effective = True  # auto-hide on small terminals
        else:
            effective = self._sidebar_hidden  # remember manual choice
        if effective == self._sidebar_hidden_applied:
            return
        self._sidebar_hidden_applied = effective
        try:
            self.query_one(".sidebar").styles.display = \
                "none" if effective else "block"
        except Exception:
            pass

    def _metric(self, label, value):
        """Label (dim) left, number (white) right-aligned in a fixed column."""
        out = Text()
        out.append(label.ljust(16), style="dim")
        out.append(str(value).rjust(10), style="white")
        return out

    def _build_context(self, total_tokens, percent):
        """Context tokens and % used: label left, value right."""
        out = Text()
        out.append("Tokens".ljust(16), style="dim")
        out.append(short_number(total_tokens).rjust(10), style="white")
        out.append("\n")
        out.append("Used".ljust(16), style="dim")
        out.append(f"{percent}%".rjust(10), style="white")
        out.append("\n")
        out.append("Spent".ljust(16), style="dim")
        out.append("-".rjust(10), style="white")
        return out

    PROVIDER_LABEL = {"GROQ": "Groq", "CLOUDFLARE": "Cloudflare",
                      "OPENROUTER": "OpenRouter"}

    def _provider_name(self, key):
        return self.PROVIDER_LABEL.get(key, str(key))

    def _fmt_num(self, value, estimated):
        if value is None or int(value) <= 0:
            return "-"
        text = short_number(int(value))
        return "~" + text if estimated else text

    def _fmt_speed(self, speed):
        if speed is None:
            return "-"
        return f"{speed} tok/s"

    def _cache_rate(self, totals):
        read = int(totals.get("cache_read", 0) or 0)
        write = int(totals.get("cache_write", 0) or 0)
        if read <= 0 and write <= 0:
            return "-"
        total = read + write
        return f"{int(round(read / float(total) * 100))}%"

    def _build_token_usage(self, used_by_provider):
        """Real per-provider usage from provider API responses.

        Input/output/reasoning/cache read/write come from the API response;
        when a provider returns none they are estimated locally and shown
        with a "~" prefix. Cost/spent show "-" (no price table in Alpha).
        """
        totals = {"input": 0, "output": 0, "reasoning": 0,
                  "cache_read": 0, "cache_write": 0}
        estimated = False
        speed = None
        for record in used_by_provider.values():
            for key in totals:
                totals[key] += int(record.get(key, 0) or 0)
            if record.get("estimated"):
                estimated = True
            if record.get("speed") is not None:
                speed = record["speed"]
        rows = [
            ("Input", self._fmt_num(totals["input"], estimated)),
            ("Output", self._fmt_num(totals["output"], estimated)),
            ("Reasoning", self._fmt_num(totals["reasoning"], estimated)),
            ("Cache read", self._fmt_num(totals["cache_read"], estimated)),
            ("Cache write", self._fmt_num(totals["cache_write"], estimated)),
            ("Cache rate", self._cache_rate(totals)),
            ("Generation speed", self._fmt_speed(speed)),
            ("Cost", "-"),
        ]
        out = Text()
        for index, (label, value) in enumerate(rows):
            out.append(self._metric(label, value))
            if index < len(rows) - 1:
                out.append("\n")
        return out

    def _build_models(self, used_by_provider):
        """Models grouped by their real provider; steps = calls this session.

        Steps reset on a new session. A @cf/... model is Cloudflare, never
        Groq.
        """
        out = Text()
        steps = memory.session_steps()
        if not steps:
            out.append("-", style="white")
            return out
        out.append("Steps this session", style="dim")
        out.append("\n\n")
        items = list(steps.items())
        for index, (name, count) in enumerate(items):
            record = used_by_provider.get(name, {})
            model = record.get("last_model") or self.app.model_used or "?"
            real = common.provider_for_model(model)
            if real and real != name:
                name = real
            out.append(self._provider_name(name), style="bold white")
            out.append("\n")
            out.append("  " + terminal.cut(str(model), 20), style="dim")
            out.append("  ")
            out.append(str(count).rjust(4), style="white")
            out.append("  calls")
            if index < len(items) - 1:
                out.append("\n\n")
        return out

    def _build_ai(self):
        """Existing Exposure data kept in a small section above Balance."""
        out = Text()
        rows = [
            ("AI name", getattr(self.app, "brain_name", "AUTO")),
            ("Auto model", getattr(self.app, "auto_line", "AUTO")),
            ("Personality", personality.current().get("name", "Normal").upper()),
            ("Safe mode", "ON" if behavior.guardrail() else "OFF"),
            ("Auto matrix", "-"),
            ("MCP connected", self._mcp_connected_count()),
            ("Files mode", "-"),
        ]
        for index, (label, value) in enumerate(rows):
            out.append(self._metric(label, value))
            if index < len(rows) - 1:
                out.append("\n")
        return out

    def _mcp_connected_count(self):
        """Number of enabled MCP servers (real config data, not faked)."""
        try:
            servers = mcp.manager().load_servers() or {}
            count = 0
            for name, spec in servers.items():
                if isinstance(spec, dict) and spec.get("enabled", True) \
                        is not False:
                    count += 1
            return count if count else "-"
        except Exception:
            return "-"

    def refresh_workspace(self):
        """Footer and sidebar follow /open and session switches."""
        path = plain(terminal.project_path())
        try:
            self.query_one(".footer-left", Static).update(path)
        except Exception:
            pass
        try:
            self.query_one("#side-project", Static).update(path)
            self._side_cache["#side-project"] = path
        except Exception:
            pass

    def refresh_mode(self):
        try:
            self.query_one("#footer-mode", Static).update(self.app.mode_text)
        except Exception:
            pass

    # ---- copy / paste -----------------------------------------------------------

    def copy_selection(self):
        """Copy only the chat selection or the focused input selection."""
        text = None
        try:
            log = self.query_one("#chat-log", ChatLog)
            selection = self.selections.get(log)
            if selection is not None:
                result = log.get_selection(selection)
                if result:
                    text = result[0].rstrip("\n") or None
        except Exception:
            text = None
        if not text:
            focused = self.app.focused
            if isinstance(focused, Input):
                text = focused.selected_text or None
        if not text:
            return False
        self.app.copy_to_clipboard(text)
        self.add_status(f"Copied {len(text)} chars.")
        return True

    def action_copy_text(self):
        """Ctrl+C: copy the selection, never the whole chat."""
        if not self.copy_selection():
            raise SkipAction()

    def paste_clipboard(self, field=None):
        """Read the system clipboard in a worker (text or image)."""
        field = field or self.query_one("#session-input", SlashInput)
        self.run_worker(partial(self._paste_work, field), thread=True,
                        exclusive=False)

    def _paste_work(self, field):
        kind, value = clipboard.read_clipboard()
        self.app.call_from_thread(self._paste_done, field, kind, value)

    def _paste_done(self, field, kind, value):
        if not getattr(field, "is_attached", False):
            return
        if kind == "image" and value:
            field.insert_image(value)
            self.add_status("[Image pasted]")
        elif kind == "text" and value:
            field.insert_paste(value)
            if field.is_long_paste(value):
                lines = len(value.splitlines())
                self.add_status(f"[Pasted {lines} lines]  "
                                "ctrl+o expand | ctrl+shift+o delete")
        elif kind == "error":
            self.add_status(f"Clipboard error: {value}")
        else:
            self.add_status("Clipboard is empty.")

    def action_expand_paste(self):
        field = self.query_one("#session-input", SlashInput)
        if field.expand_last_paste():
            self.add_status("Paste expanded.")
        else:
            self.add_status("No paste block to expand.")

    def action_remove_paste(self):
        field = self.query_one("#session-input", SlashInput)
        if field.remove_last_paste():
            self.add_status("Paste block deleted.")
        else:
            self.add_status("No paste block to delete.")

    def action_toggle_mouse_mode(self):
        """Ctrl+M / Alt+M: app selection <-> terminal native selection."""
        if self.mouse_mode == "app":
            self.mouse_mode = "terminal"
            self._set_terminal_mouse(False)
            self._hide_sidebar(True)
            if self._terminal_timer is not None:
                self._terminal_timer.stop()
            self._terminal_timer = self.set_timer(
                self.TERMINAL_MOUSE_SECONDS,
                partial(self._end_terminal_mouse, announce=True))
            self.add_status(
                f"MOUSE MODE: TERMINAL for {self.TERMINAL_MOUSE_SECONDS}s - "
                "sidebar hidden. Drag to select, then it returns to app mode.")
        else:
            self._end_terminal_mouse(announce=True)

    def _hide_sidebar(self, hidden):
        try:
            sidebar = self.query_one(".sidebar")
            sidebar.styles.display = "none" if hidden else "block"
        except Exception:
            pass

    def _end_terminal_mouse(self, announce=False):
        """Leave terminal native mode (timer or Ctrl+M/Alt+M)."""
        if self._terminal_timer is not None:
            self._terminal_timer.stop()
            self._terminal_timer = None
        if self.mouse_mode != "terminal":
            return
        self.mouse_mode = "app"
        self._set_terminal_mouse(True)
        self._hide_sidebar(False)
        if announce:
            self.add_status("MOUSE MODE: APP - chat and input only, theme "
                            "highlight.")

    def _set_terminal_mouse(self, enabled: bool):
        """Turn terminal mouse reporting on/off (native selection when off)."""
        try:
            driver = self.app._driver
            if driver is None:
                return
            if enabled:
                driver.write("\x1b[?1000h\x1b[?1003h\x1b[?1015h\x1b[?1006h")
            else:
                driver.write("\x1b[?1000l\x1b[?1003l\x1b[?1015l\x1b[?1006l")
            driver.flush()
        except Exception:
            pass

    def on_mouse_down(self, event):
        """Right click on the chat: copy the selection only."""
        if event.button != 3:
            return
        if self.copy_selection():
            event.stop()

    def on_mouse_up(self, event):
        """A drag released outside the chat must not keep extending later."""
        try:
            self.query_one("#chat-log", ChatLog).end_drag()
        except Exception:
            pass

    # ---- session tabs -----------------------------------------------------------

    def _session_by_file(self, session_file):
        for session in memory.list_sessions():
            if session["file"] == session_file:
                return session
        return None

    def restore_tabs(self):
        """Reopen the tabs saved in memory/open_tabs.json."""
        active = memory.active_session()["file"]
        self.tabs = [f for f in memory.load_open_tabs() if self._session_by_file(f)]
        if active not in self.tabs:
            self.tabs.append(active)
        for session_file in self.tabs:
            self._mount_tab(session_file)
        memory.save_open_tabs(self.tabs)
        self.update_active_tabs()

    def sync_tabs(self):
        """Make sure the active session always has a tab."""
        active = memory.active_session()["file"]
        if active not in self.tabs:
            self.tabs.append(active)
            self._mount_tab(active)
            memory.save_open_tabs(self.tabs)
        self.update_active_tabs()

    def _mount_tab(self, session_file):
        if session_file in self.tab_widgets:
            return
        session = self._session_by_file(session_file)
        if not session:
            return
        tab = SessionTab(session)
        self.tab_widgets[session_file] = tab
        self.query_one("#tab-list", Horizontal).mount(tab)

    TAB_WIDTH = 24

    def _short_name(self, name):
        if len(name) <= self.TAB_WIDTH:
            return name
        return name[:self.TAB_WIDTH - 3] + "..."

    def _marquee_window(self, name):
        loop = name + "    "
        offset = self._marquee_offset % len(loop)
        return (loop + loop)[offset:offset + self.TAB_WIDTH]

    def _sync_marquee(self):
        """Run the marquee timer only while the active tab name is too long."""
        tab = self.tab_widgets.get(self._shown_active)
        needed = tab is not None and len(tab.full_name) > self.TAB_WIDTH
        if needed and self._marquee_timer is None:
            self._marquee_timer = self.set_interval(0.35, self._marquee_tick)
        elif not needed and self._marquee_timer is not None:
            self._marquee_timer.stop()
            self._marquee_timer = None

    def _marquee_tick(self):
        """Slow right-to-left scroll for the active tab's long name."""
        tab = self.tab_widgets.get(self._shown_active)
        if tab is None or len(tab.full_name) <= self.TAB_WIDTH:
            self._sync_marquee()
            return
        self._marquee_offset += 1
        tab.name_widget.update(self._marquee_window(tab.full_name))

    def refresh_tab_names(self):
        """Pick up auto names and /rename without reloading the chat."""
        names = {session["file"]: session["name"]
                 for session in memory.list_sessions()}
        for session_file, tab in self.tab_widgets.items():
            name = names.get(session_file)
            if not name:
                continue
            tab.full_name = name
            tab.name_widget.full_name = name
            tab.name_widget.tooltip = name
        self.update_active_tabs()
        self.refresh_sidebar()

    def update_active_tabs(self):
        active = memory.active_session()["file"]
        if active != self._shown_active:
            self._shown_active = active
            self._marquee_offset = 0
        for session_file, tab in self.tab_widgets.items():
            is_active = session_file == active
            tab.set_class(is_active, "active")
            tab.name_widget.set_class(is_active, "active")
            tab.close_widget.set_class(is_active, "active")
            if is_active and len(tab.full_name) > self.TAB_WIDTH:
                tab.name_widget.update(self._marquee_window(tab.full_name))
            elif is_active:
                tab.name_widget.update(tab.full_name)
            else:
                tab.name_widget.update(self._short_name(tab.full_name))
        self._sync_marquee()

    def activate_tab(self, session_file):
        if session_file not in self.tab_widgets:
            return
        if memory.active_session()["file"] == session_file:
            self.update_active_tabs()
            self.query_one("#session-input", Input).focus()
            return
        sessions = memory.list_sessions()
        number = next((index for index, session in enumerate(sessions, 1)
                       if session["file"] == session_file), None)
        if number is None:
            return
        self.app.switch_session(number)

    def new_tab(self):
        self.app.new_session()
        active = memory.active_session()["file"]
        if active not in self.tabs:
            self.tabs.append(active)
            self._mount_tab(active)
        memory.save_open_tabs(self.tabs)
        self.update_active_tabs()

    def rename_tab(self, session_file):
        """Double click a tab: ask for a new session name."""
        session = self._session_by_file(session_file)
        if not session:
            return
        self.app.push_screen(
            TextInputScreen(f"Rename session: {session['name']}"),
            lambda name: self._rename_tab_result(session_file, name))

    def _rename_tab_result(self, session_file, name):
        clean = " ".join(str(name or "").split())
        if not clean:
            return
        if memory.active_session()["file"] != session_file:
            sessions = memory.list_sessions()
            number = next((index for index, session in enumerate(sessions, 1)
                           if session["file"] == session_file), None)
            if number is None:
                return
            self.app.switch_session(number)
        renamed = memory.rename_session(clean)
        if not renamed:
            return
        tab = self.tab_widgets.get(session_file)
        if tab is not None:
            tab.full_name = renamed
            tab.name_widget.full_name = renamed
            tab.name_widget.tooltip = renamed
        self.update_active_tabs()
        self.refresh_sidebar()

    def request_close_tab(self, session_file):
        tab = self.tab_widgets.get(session_file)
        if tab is None:
            return
        session = self._session_by_file(session_file)
        count = len(session.get("messages", [])) if session else 0
        if count:
            question = (f"Close tab '{tab.full_name}'?\n"
                        f"This chat has {count} messages. The session file "
                        "is kept.")
            self.app.push_screen(
                ConfirmScreen(question),
                lambda answer: self.close_tab(session_file) if answer else None)
        else:
            self.close_tab(session_file)

    def close_tab(self, session_file):
        """Remove a tab only. The session JSON file is never deleted."""
        if session_file not in self.tabs:
            return
        index = self.tabs.index(session_file)
        active = memory.active_session()["file"]
        self.tabs.pop(index)
        tab = self.tab_widgets.pop(session_file, None)
        if tab is not None:
            tab.remove()
        memory.save_open_tabs(self.tabs)
        if session_file == active:
            if self.tabs:
                neighbor = self.tabs[min(index, len(self.tabs) - 1)]
                self.activate_tab(neighbor)
            else:
                self.new_tab()
        else:
            self.update_active_tabs()

    def _cycle_tab(self, direction):
        if len(self.tabs) < 2:
            return
        active = memory.active_session()["file"]
        index = self.tabs.index(active) if active in self.tabs else 0
        target = self.tabs[(index + direction) % len(self.tabs)]
        self.activate_tab(target)

    def action_next_tab(self):
        self._cycle_tab(1)

    def action_prev_tab(self):
        self._cycle_tab(-1)

    # ---- slash menu -------------------------------------------------------------

    @property
    def slash_items(self):
        query = self.slash_filter.lower()
        return [(name, text) for name, text in SLASH_COMMANDS
                if name[1:].startswith(query)]

    def open_slash_menu(self, value):
        query = value[1:] if value.startswith("/") else ""
        if " " in query:
            self.close_slash_menu()
            return
        self.slash_filter = query
        self.slash_index = 0
        if query and not self.slash_items:
            self.close_slash_menu()
            return
        self.slash_visible = True
        self.query_one("#slash-wrap").remove_class("hidden")
        self.render_slash_menu()

    def close_slash_menu(self):
        self.slash_visible = False
        self.query_one("#slash-wrap").add_class("hidden")

    def slash_click(self, row):
        """Click a slash command row: fill it into the input."""
        if not self.slash_visible:
            return
        items = self.slash_items
        if 0 <= row < len(items):
            self.slash_index = row
            self.handle_slash_key("enter")

    def render_slash_menu(self):
        items = self.slash_items
        self.slash_index = min(self.slash_index, max(0, len(items) - 1))
        rows = []
        accent = getattr(self.app, "theme_accent", "#7aa2f7")
        grey = getattr(self.app, "theme_grey", "#9aa5ce")
        for number, (name, text) in enumerate(items):
            line = Text()
            if number == self.slash_index:
                line.append(f"> {name:<10}{text}", style=command_palette.SELECTED)
            else:
                line.append(f"  {name:<10}", style=f"bold {accent}")
                line.append(text, style=grey)
            rows.append(line)
        if not rows:
            rows.append(Text("  (no command)", style=grey))
        menu = Text()
        for number, row in enumerate(rows):
            if number:
                menu.append("\n")
            menu.append(row)
        self.query_one("#slash-menu", Static).update(menu)

    def handle_slash_key(self, key):
        items = self.slash_items
        if key == "escape":
            self.close_slash_menu()
            return
        if key == "up":
            self.slash_index = max(0, self.slash_index - 1)
            self.render_slash_menu()
            return
        if key == "down":
            self.slash_index = min(max(0, len(items) - 1), self.slash_index + 1)
            self.render_slash_menu()
            return
        if key in ("enter", "tab") and items:
            name = items[self.slash_index][0]
            field = self.query_one("#session-input", Input)
            field.value = name + " "
            field.cursor_position = len(field.value)
            self.close_slash_menu()

    @on(Input.Changed, "#session-input")
    def _input_changed(self, event):
        value = event.value
        if value.startswith("/") and not value.startswith("//"):
            self.open_slash_menu(value)
        else:
            self.close_slash_menu()

    @on(Input.Submitted, "#session-input")
    def _submit(self, event):
        field = self.query_one("#session-input", SlashInput)
        text, images = field.consume(event.value)
        field.value = ""
        self.close_slash_menu()
        if text or images:
            self.app.send_message(text, images=images)
