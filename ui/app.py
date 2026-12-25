"""Textual app controller for EXPOSURE CODE.

Brain, OpenRouter, tools and memory stay unchanged. This module only wires
their existing terminal output into the Textual screens.
"""
import os
import re
import threading
from contextlib import contextmanager
from functools import partial

from rich.style import Style
from rich.text import Text
from textual.app import App
from textual.binding import Binding
from textual.widgets import Input, Static

from commands.help import KEYS, ROWS
from core import (
    BASE_DIR,
    account,
    behavior,
    brain,
    load_config,
    log_error,
    mcp,
    memory,
    model_select,
    permissions,
    personality,
    project_memory,
    router,
    save_config,
    workspace,
)
from core.updater import read_local_version
from providers import catalog, last_provider, openrouter, set_last_provider
from tools import get_root, screenshot, set_root
from ui import clipboard, command_palette, terminal
from ui.command_palette import (
    CommandPaletteScreen,
    ConfirmScreen,
    InfoScreen,
    ListMenuScreen,
    SessionSwitchScreen,
    TextInputScreen,
    palette_items,
)
from ui.home_screen import HomeScreen
from ui.session_screen import SessionScreen, image_path

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")

# name, CSS class, background, accent, text, grey
# Tokyo Night is the default theme (the base stylesheet matches it).
DEFAULT_THEME = "Tokyo Night"
THEMES = [
    {"name": "Tokyo Night", "css": "theme-tokyo-night", "bg": "#1a1b26",
     "accent": "#7aa2f7", "text": "#c0caf5", "grey": "#9aa5ce"},
    {"name": "Exposure", "css": "theme-exposure", "bg": "#0a0a0a",
     "accent": "#ffd400", "text": "#ffffff", "grey": "#888888"},
    {"name": "Hacker", "css": "theme-hacker", "bg": "#050505",
     "accent": "#00ff66", "text": "#ccffcc", "grey": "#557755"},
    {"name": "Cyber", "css": "theme-cyber", "bg": "#0d0618",
     "accent": "#b366ff", "text": "#ffffff", "grey": "#8877aa"},
    {"name": "Ocean", "css": "theme-ocean", "bg": "#04121f",
     "accent": "#00d4ff", "text": "#ffffff", "grey": "#6688aa"},
    {"name": "Blood", "css": "theme-blood", "bg": "#120505",
     "accent": "#ff3344", "text": "#ffffff", "grey": "#aa7777"},
    {"name": "Sakura Pink", "css": "theme-sakura", "bg": "#140812",
     "accent": "#ff66bb", "text": "#fff0f7", "grey": "#aa88aa"},
    {"name": "Matrix", "css": "theme-matrix", "bg": "#021004",
     "accent": "#33ff66", "text": "#d0ffd8", "grey": "#4d7a55"},
    {"name": "Sunset", "css": "theme-sunset", "bg": "#1a0b05",
     "accent": "#ff8c42", "text": "#fff3e6", "grey": "#a87555"},
    {"name": "Midnight", "css": "theme-midnight", "bg": "#05080f",
     "accent": "#7aa2ff", "text": "#e8eeff", "grey": "#5f6d92"},
    {"name": "Forest", "css": "theme-forest", "bg": "#07120b",
     "accent": "#7ee787", "text": "#e6ffe9", "grey": "#6b8f70"},
    {"name": "Mono", "css": "theme-mono", "bg": "#0b0b0b",
     "accent": "#e8e8e8", "text": "#ffffff", "grey": "#909090"},
    {"name": "Amber CRT", "css": "theme-amber", "bg": "#120c02",
     "accent": "#ffb000", "text": "#ffe9c2", "grey": "#9a7d4a"},
    {"name": "Vaporwave", "css": "theme-vaporwave", "bg": "#120a1e",
     "accent": "#ff71ce", "text": "#e8f0ff", "grey": "#7a6a9a"},
    {"name": "Ice", "css": "theme-ice", "bg": "#061018",
     "accent": "#9fe8ff", "text": "#f0fbff", "grey": "#6a8b9a"},
    {"name": "Ember", "css": "theme-ember", "bg": "#140804",
     "accent": "#ff6b35", "text": "#ffe8dd", "grey": "#a06a55"},
]


def find_theme(name):
    """Theme by name, ignoring case. Default is Tokyo Night."""
    wanted = str(name or "").strip().lower()
    for theme in THEMES:
        if theme["name"].lower() == wanted:
            return theme
    return THEMES[0]


class ExposureApp(App):
    """Main app: Home, command popup and Session chat."""

    CSS_PATH = "style.tcss"

    BINDINGS = [
        Binding("shift+p", "commands", "Commands", priority=True),
        Binding("ctrl+p", "commands", "Commands", show=False, priority=True),
    ]

    def __init__(self, config=None, folder=None):
        super().__init__()
        self.config = config or load_config()
        self.folder = os.path.abspath(folder or get_root())
        set_root(self.folder)
        self.state = {"config": self.config, "history": memory.load_history(),
                      "workspace": self.folder}
        self.model_used = self.config.get("model", "?")
        self.files_read = []
        self.busy = False
        theme = find_theme(self.config.get("theme"))
        self.theme_name = theme["name"]
        self.theme_accent = theme["accent"]
        self.theme_text = theme["text"]
        self.theme_grey = theme["grey"]
        self.theme_bg = theme["bg"]
        self.mode = "normal"          # normal | thinking | fast
        self.agent = bool(self.config.get("agent", False))
        # A /model choice is a lock: it survives a restart and always wins.
        self.manual_model = (self.config.get("model")
                             if self.config.get("manual_lock") else None)
        self.auto_line = "AUTO"
        self._steps_seen = set()
        self._last_run_failed = False
        self._stream_text = ""
        self._pending_events = []
        self._ui_thread = None
        self._vision_restore = None
        self._message_worker = None
        self._interrupted = False

    @property
    def footer_text(self):
        return get_root()

    def copy_to_clipboard(self, text):
        """Terminal copy plus the real Windows clipboard (when available)."""
        super().copy_to_clipboard(text)
        clipboard.set_text(text)

    @property
    def brain_name(self):
        used = last_provider()
        if used:
            return used
        provider = str(self.config.get("provider", "")).upper()
        return provider if provider and provider != "AUTO" else "AUTO"

    @property
    def mode_text(self):
        mode = {"thinking": "THINKING", "fast": "FAST"}.get(self.mode, "NORMAL")
        text = f"MODE: {mode}"
        if self.agent:
            text += " | AGENT ON"
        return text

    def help_text(self):
        """Rich help for the Ctrl+P Help menu, styled with the active theme."""
        accent = getattr(self, "theme_accent", "#7aa2f7")
        grey = getattr(self, "theme_grey", "#9aa5ce")
        width = max(len(name) for name, _ in ROWS + KEYS) + 2
        out = Text()
        for title, rows in (("COMMANDS", ROWS), ("KEYS & UI", KEYS)):
            out.append(title + "\n", style=f"bold {accent}")
            for name, description in rows:
                out.append("  ")
                out.append(name.ljust(width), style=accent)
                out.append(description + "\n", style=grey)
            out.append("\n")
        out.append("up/down select | enter open | click a command | esc close", style=grey)
        out.append("\n\n")
        out.append("Exposure Code Alpha\n", style=f"bold {accent}")
        out.append("Created by Alief, 18, passionate in IT field\n", style=grey)
        out.append("© 2026 Alief | GitHub: khai88078-byte\n", style=grey)
        out.append("Alpha version. Expect bugs.", style=grey)
        return out

    def compose(self):
        return []

    def on_mount(self):
        self._ui_thread = threading.get_ident()
        terminal.set_sink(TextualSink(self))
        behavior.ensure_template()
        self.apply_theme(self.config.get("theme") or DEFAULT_THEME)
        memory.set_session_workspace(self.folder)
        memory.set_usage_listener(self.refresh_sidebar)
        workspace.add_recent(self.folder)
        self.push_screen(HomeScreen())

    def on_unmount(self):
        terminal.set_sink(None)
        memory.set_usage_listener(None)
        mcp.stop_all()
        for event in list(self._pending_events):
            event.set()
        self._pending_events.clear()

    # ---- thread / output bridge -------------------------------------------------

    def _ui_call(self, callback, *args, **kwargs):
        """Run a UI callback from either the UI thread or a worker thread."""
        if threading.get_ident() == self._ui_thread:
            return callback(*args, **kwargs)
        return self.call_from_thread(callback, *args, **kwargs)

    @contextmanager
    def _thinking(self, label="thinking..."):
        # Keep the animation running between rounds. It stops only when the
        # final reply (or an error) is done, in _finish_message.
        self._ui_call(self._start_thinking, "THINKING...")
        yield

    def _set_model(self, name):
        self.model_used = str(name or "")
        self._ui_call(self._refresh_model_lines)

    def _set_session(self, name):
        self._ui_call(self.refresh_sidebar)

    def _action(self, text):
        value = str(text)
        self._ui_call(self._show_task, value)
        if value.startswith("attached "):
            self._ui_call(self.note_file, value[len("attached "):].strip())
        if self.agent:
            kind = value.split(maxsplit=1)[0].upper() if value else ""
            if kind in ("READ", "LIST", "SEARCH", "INDEX", "STRUCTURE",
                        "LINT", "DIFF", "ATTACHED"):
                self._ui_call(self._add_agent_step, "READ", value)
            elif kind in ("CREATE", "EDIT", "DELETE", "OVERWRITE"):
                self._ui_call(self._add_agent_step, "EDIT", value)
            elif kind in ("RUN", "TEST"):
                self._ui_call(self._add_agent_step, "TEST", value)

    def _ask(self, screen, convert, default=""):
        """Bridge a synchronous ask_* call to a Textual modal."""
        if threading.get_ident() == self._ui_thread:
            return convert(None)
        done = threading.Event()
        result = {}

        def finish(value):
            result["value"] = convert(value)
            if done in self._pending_events:
                self._pending_events.remove(done)
            done.set()

        self._pending_events.append(done)
        self.call_from_thread(self.push_screen, screen, finish)
        if not done.wait(timeout=600):
            if done in self._pending_events:
                self._pending_events.remove(done)
        return result.get("value", default)

    def _ask_yes_no(self, question):
        return self._ask(ConfirmScreen(question),
                         lambda answer: bool(answer), default=False)

    def _ask_text(self, label):
        return self._ask(TextInputScreen(label),
                         lambda answer: str(answer or ""), default="")

    # ---- screen helpers ---------------------------------------------------------

    def _session_screen(self):
        for screen in reversed(self.screen_stack):
            if isinstance(screen, SessionScreen):
                return screen
        return None

    def _start_thinking(self, label="THINKING..."):
        screen = self._session_screen()
        if screen:
            screen.start_thinking(label)

    def _stop_thinking(self):
        screen = self._session_screen()
        if screen:
            screen.stop_thinking()

    def _show_task(self, value):
        """Turn a tool line into the live task status."""
        parts = str(value or "").split(maxsplit=1)
        kind = parts[0].lower() if parts else ""
        rest = parts[1].strip() if len(parts) > 1 else ""
        short = terminal.cut(rest, 32)
        if kind == "attached":
            label = f"READING {os.path.basename(rest)}..."
        elif kind == "read":
            label = f"READING {short}..."
        elif kind in ("list", "search"):
            label = "SEARCHING files..."
        elif kind in ("create", "overwrite"):
            label = f"CREATING {short}..."
        elif kind == "edit":
            label = f"EDITING {short}..."
        elif kind == "delete":
            label = f"DELETING {short}..."
        elif kind == "run":
            label = "RUNNING command..."
        elif kind:
            label = terminal.cut(str(value).upper(), 40) + "..."
        else:
            return
        screen = self._session_screen()
        if screen:
            screen.set_status(label)

    def _status_line(self, text):
        screen = self._session_screen()
        if screen:
            screen.add_status(text)

    def _append_user(self, text):
        screen = self._session_screen()
        if screen:
            screen.add_message("YOU", text)

    def _append_assistant(self, text):
        if self._interrupted:
            # Late reply from a request that could not be cancelled: ignore it,
            # do not crash and do not lock model switching.
            self._interrupted = False
            self._stream_text = ""
            self.busy = False
            self._message_worker = None
            screen = self._session_screen()
            if screen:
                screen.stop_thinking()
                screen.show_esc_hint(False)
                try:
                    screen.query_one("#session-input", Input).focus()
                except Exception:
                    pass
            return
        self._stream_text = ""
        screen = self._session_screen()
        if screen:
            screen.clear_stream()
            screen.add_message("EXPOSURE", text)

    def _append_delta(self, text):
        """A streamed piece: show it while the spinner timer keeps running."""
        self._stream_text += str(text)
        screen = self._session_screen()
        if screen:
            screen.show_stream(self._stream_text)

    def _refresh_tab_names(self):
        screen = self._session_screen()
        if screen:
            screen.refresh_tab_names()

    def _refresh_model_lines(self):
        self.refresh_sidebar()

    def _refresh_input_status(self):
        """Refresh the Kilo-style status line under the input field."""
        screen = self._session_screen()
        if screen:
            screen.refresh_input_status()

    def _refresh_input_accent(self):
        """Paint the left input accent bar in the current theme color."""
        screen = self._session_screen()
        if screen:
            screen.refresh_input_accent()

    def refresh_sidebar(self):
        self._ui_call(self._refresh_sidebar_now)

    def _refresh_sidebar_now(self):
        screen = self._session_screen()
        if screen:
            screen.refresh_sidebar()

    def _refresh_workspace_now(self):
        for screen in self.screen_stack:
            if isinstance(screen, SessionScreen):
                screen.refresh_workspace()
            elif isinstance(screen, HomeScreen):
                try:
                    screen.query_one(".footer-left", Static).update(get_root())
                except Exception:
                    pass

    def _use_session_workspace(self, session):
        """A switched session brings its saved workspace folder back."""
        path = (session or {}).get("workspace")
        if path and os.path.isdir(path):
            set_root(path)
            self.folder = path
        else:
            self.folder = get_root()
            memory.set_session_workspace(self.folder)
        self.state["workspace"] = self.folder
        return self.folder

    def change_workspace(self, path):
        """Open another workspace folder (config and memory do not move)."""
        try:
            full = workspace.use_folder(path, base=get_root())
        except (ValueError, OSError) as error:
            self._ui_call(self._status_line, f"ERROR: {error}")
            return None
        self.folder = full
        self.state["workspace"] = full
        memory.set_session_workspace(full)
        self._ui_call(self._refresh_workspace_now)
        self._ui_call(self.refresh_sidebar)
        self._ui_call(self._status_line, f"Workspace: {full}")
        return full

    def note_file(self, path):
        if path and path not in self.files_read:
            self.files_read.append(path)
            self.refresh_sidebar()

    def open_chat(self, initial=None):
        if not self._session_screen():
            self.push_screen(SessionScreen(initial))

    def _after_session_change(self, message=None):
        screen = self._session_screen()
        if screen:
            screen.load_history()
            if message:
                screen.add_status(message)
            screen.refresh_sidebar()
            screen.refresh_workspace()
            try:
                screen.query_one("#session-input", Input).focus()
            except Exception:
                pass

    def clear_chat(self):
        self._after_session_change()

    def new_session(self, name=None):
        session = memory.new_session(name, workspace=get_root())
        self._use_session_workspace(session)
        self.state["history"] = memory.load_history()
        self.state["sent_files"] = set()
        self.files_read = []
        terminal.reset_tokens()
        if not self._session_screen():
            self.push_screen(SessionScreen())
        self.call_later(self._after_session_change,
                        f"New session: {session['name']}")

    def switch_session(self, number):
        session = memory.switch_session(number)
        if session is None:
            self._status_line("ERROR: No session with that number.")
            return
        self._use_session_workspace(session)
        self.state["history"] = memory.load_history()
        self.state["sent_files"] = set()
        self.files_read = []
        terminal.reset_tokens()
        if not self._session_screen():
            self.push_screen(SessionScreen())
        self.call_later(self._after_session_change,
                        f"Switched to: {session['name']}")

    def _prepare_model(self, text, images=None):
        """Pick a model for this message unless /model set a manual one."""
        if images:
            # An image needs a vision model. A manual vision model wins;
            # otherwise switch for this one message and switch back after.
            if self.manual_model and model_select.supports_vision(
                    self.manual_model):
                self.auto_line = f"MANUAL: {self.manual_model}"
                self.refresh_sidebar()
                return
            if self._vision_restore is None:
                self._vision_restore = (
                    self.state["config"].get("provider"),
                    self.state["config"].get("model"))
            name = model_select.VISION_MODEL
            self.state["config"]["model"] = name
            self.state["config"]["provider"] = "OPENROUTER"
            set_last_provider("OPENROUTER")
            self.auto_line = f"IMAGE/VISION (temporary): {name}"
            terminal.set_model(name)
            self.refresh_sidebar()
            return
        if self.manual_model:
            # Locked: no scoring, no auto-pick, the provider never changes.
            self.auto_line = f"MANUAL: {self.manual_model}"
            self.refresh_sidebar()
            return
        if not behavior.auto_switch():
            self.auto_line = f"LOCKED: {self.state['config'].get('model', '?')}"
            self.refresh_sidebar()
            return
        name, kind, label = model_select.choose(text, self.mode)
        # Only the model changes here, never the provider.
        self.state["config"]["model"] = name
        self.auto_line = f"{label}: {name}"
        if str(self.state["config"].get("provider", "")).upper() == "AUTO":
            set_last_provider("")
        # Update MODEL in the sidebar right away, not after the reply.
        terminal.set_model(name)
        self.refresh_sidebar()

    def _add_agent_step(self, name, detail=""):
        if not self.agent or name in self._steps_seen:
            return
        self._steps_seen.add(name)
        screen = self._session_screen()
        if screen:
            screen.add_step(name, detail)

    def _refresh_mode(self):
        for screen in self.screen_stack:
            if isinstance(screen, SessionScreen):
                screen.refresh_mode()
            elif isinstance(screen, HomeScreen):
                try:
                    screen.query_one("#home-mode", Static).update(self.mode_text)
                except Exception:
                    pass

    def set_mode(self, mode):
        """Toggle thinking/fast mode. Choosing it again goes back to normal."""
        self.mode = "normal" if self.mode == mode else mode
        label = self.mode.upper()
        self._status_line(f"Mode: {label}")
        self._refresh_mode()
        self._refresh_input_status()

    def toggle_agent(self):
        self.agent = not self.agent
        self.state["config"]["agent"] = self.agent
        save_config(self.state["config"])  # kept after a restart
        message = f"AGENT MODE {'ON' if self.agent else 'OFF'}"
        self._status_line(message)
        self.notify(message)
        self._refresh_mode()
        self.refresh_sidebar()

    def select_model(self, name):
        if isinstance(name, tuple):
            self.select_provider_model(*name)
            return
        if not name:
            return
        if name == "__auto__":
            self.manual_model = None
            self.auto_line = "AUTO"
            self.state["config"]["provider"] = "AUTO"
            self.state["config"]["manual_lock"] = False
            set_last_provider("")
            self._status_line("Model: auto pick")
            self.refresh_sidebar()
            return
        self.manual_model = str(name)
        self.auto_line = f"MANUAL: {name}"
        self.state["config"]["model"] = str(name)
        self.state["config"]["manual_lock"] = True
        self.model_used = str(name)
        save_config(self.state["config"])
        terminal.set_model(str(name))
        try:
            openrouter.reset_failures()
        except Exception:
            pass
        self._status_line(f"Model: {name}")
        self.refresh_sidebar()
        self._refresh_input_status()

    def select_provider_model(self, provider, model):
        """Manual /model choice from the full provider list."""
        provider = str(provider).upper()
        model = str(model)
        self.manual_model = model
        self.model_used = model
        self.auto_line = f"MANUAL: {provider} | {model}"
        self.state["config"]["provider"] = provider
        self.state["config"]["model"] = model
        self.state["config"]["manual_lock"] = True
        set_last_provider(provider)
        save_config(self.state["config"])
        log_error(f"MODEL_LOCK provider={provider.lower()} model={model} "
                  f"auto_switch={str(behavior.auto_switch()).lower()}")
        terminal.set_model(model)
        try:
            openrouter.reset_failures()
        except Exception:
            pass
        self._status_line(f"Model: {provider} | {model}")
        self.refresh_sidebar()
        self._refresh_input_status()

    # ---- commands / palette -----------------------------------------------------

    def palette_items(self):
        """Ctrl+P entries with the current ON/OFF state in the labels."""
        return palette_items(behavior.load(), self.agent,
                             permissions.mode().upper(), account.summary())

    def action_commands(self):
        self.open_commands_context(None)

    def open_commands_context(self, key=None, category=None):
        """Open the Command Center, optionally at a category/command."""
        if isinstance(self.screen, (CommandPaletteScreen, ListMenuScreen,
                                    InfoScreen, ConfirmScreen, TextInputScreen)):
            return
        self.push_screen(
            CommandPaletteScreen(self.palette_items(), self._palette_toggle,
                                 initial_key=key, initial_category=category),
            self._palette_result)

    def _menu_back_to(self, category=None, key=None):
        """Return to command menu at previous level (never hard-exit)."""
        self.call_after_refresh(partial(self.open_commands_context, key, category))

    def _palette_toggle(self, key):
        """A state entry was clicked: change it and return the new labels."""
        if key == "permission":
            modes = ("ask", "read", "full")
            current = permissions.mode()
            next_mode = modes[(modes.index(current) + 1) % len(modes)] \
                if current in modes else "ask"
            permissions.set_mode(next_mode)
            self._status_line("Permission mode: " + permissions.summary())
        elif key == "agent":
            self.toggle_agent()
        else:
            self.toggle_behavior(key)
        return self.palette_items()

    def _palette_result(self, result):
        if not result:
            return
        # Backward compat: old string result.
        if isinstance(result, str):
            self.run_palette_item(result, None)
            return
        if result.get("action") == "open":
            self.run_palette_item(result.get("key"), result.get("category"))

    def run_palette_item(self, key, category=None):
        if key == "model":
            self.show_model_menu(category)
        elif key == "session":
            self.show_session_menu(category)
        elif key == "new":
            self.new_session()
            self._menu_back_to(category)
        elif key == "settings":
            self._push_info("SETTINGS", self.settings_text(),
                            "Commands > System > Settings", category)
        elif key == "status":
            self._push_info("STATUS", self.status_text(),
                            "Commands > System > Status", category)
        elif key == "theme":
            self.show_theme_menu(category)
        elif key == "thinking":
            self.set_mode("thinking")
            self._menu_back_to(category)
        elif key == "fast":
            self.set_mode("fast")
            self._menu_back_to(category)
        elif key == "agent":
            self.toggle_agent()
            self._menu_back_to(category)
        elif key == "open_folder":
            self.show_open_folder(category)
        elif key == "recent_folders":
            self.show_recent_folders(category)
        elif key == "reset_usage":
            self.show_reset_usage(category)
        elif key == "personality":
            self.show_personality_menu(category)
        elif key == "open_behavior":
            self.open_behavior_file()
            self._menu_back_to(category)
        elif key == "reload_behavior":
            self.reload_behavior()
            self._menu_back_to(category)
        elif key == "mcp":
            self.open_mcp_servers(category)
        elif key == "mcp_tools":
            self.open_mcp_tools(category)
        elif key in behavior.BOOL_SETTINGS:
            self.toggle_behavior(key)
            self._menu_back_to(category)
        elif key == "update":
            self._run_update_ui(category)
        elif key in ("run_tests", "lint", "secrets", "index", "memory",
                     "export"):
            commands = {
                "run_tests": "/test",
                "lint": "/lint",
                "secrets": "/secrets",
                "index": "/index build",
                "memory": "/memory",
                "export": "/export",
            }
            self._route_slash(commands[key])
            self._menu_back_to(category)
        elif key == "account":
            from ui.guides import plain_guide
            self._push_info("ACCOUNT", plain_guide("account") + "\\n\\n" +
                            "\\n".join(account.status_lines()),
                            "Commands > System > Account", category)
        elif key == "help":
            self._push_info("HELP", self.help_text(),
                            "Commands > System > Help", category)

    def _run_update_ui(self, category=None):
        """Run safe updater from Ctrl+P / button (own worker)."""
        if self.busy:
            self._status_line("Already working. Wait for the current answer.")
            return
        self.busy = True
        self._append_user("/update")
        self.run_worker(partial(self._update_worker, category),
                        thread=True, exclusive=True, exit_on_error=False)

    def _update_worker(self, category=None):
        try:
            self._update_inline(category)
        except Exception as error:
            log_error("update ui", error)
            self._ui_call(self._status_line, f"ERROR: {error}")
        finally:
            self._ui_call(self._finish_update_worker)

    def _update_inline(self, category=None):
        """Run safe updater (caller manages busy/thinking lifecycle)."""
        from core import updater
        self._ui_call(self._start_thinking, "CHECKING FOR UPDATES...")
        result = updater.perform_update(confirm=self._ask_yes_no)
        lines = list(result.get("lines", []))
        msg = str(result.get("message", ""))
        body = "\n".join(lines + (["", msg] if msg else []))
        self._ui_call(self._stop_thinking)
        self._ui_call(self._push_info, "UPDATE", body,
                      "Commands > System > Update", category)
        if result.get("ok"):
            self._ui_call(self._status_line, msg)
        else:
            self._ui_call(self._status_line, "ERROR: " + msg)

    def _finish_update_worker(self):
        self.busy = False
        self._stop_thinking()
        screen = self._session_screen()
        if screen:
            try:
                screen.query_one("#chat-input", Input).focus()
            except Exception:
                pass

    def _push_info(self, title, body, breadcrumb, category, buttons=None):
        screen = InfoScreen(title, body, buttons=buttons, breadcrumb=breadcrumb)
        self.push_screen(screen, partial(self._info_result, category))

    def _info_result(self, category, result):
        if not isinstance(result, dict):
            return
        if result.get("action") == "back":
            self._menu_back_to(category)
        # exit = close whole menu (do nothing)

    def open_mcp_servers(self, category=None):
        """Connect the MCP servers in a worker, then show their status."""
        self.run_worker(partial(self._mcp_worker, category),
                        thread=True, exclusive=False)

    def _mcp_worker(self, category=None):
        from core import mcp
        from ui.guides import plain_guide

        try:
            lines = list(mcp.status_lines())
        except Exception as error:
            log_error("mcp worker", error)
            lines = [f"Error: {error}"]
        lines.append("")
        lines.append("MCP is discovery only: /mcp reload, /mcp stop <name>, "
                     "/mcp enable <name>, /mcp disable <name>, "
                     "/mcp tools <name>.")
        body = plain_guide("mcp") + "\\n\\nYOUR SERVERS\\n" + "\\n".join(lines)
        def _show():
            self._push_info(
                "MCP SERVERS", body,
                "Commands > MCP > Servers", category,
                [("MCP Tools", "mcp_tools")])
        self._ui_call(_show)

    def open_mcp_tools(self, category=None):
        """Show MCP tools panel (menu stays open on back)."""
        self.run_worker(partial(self._mcp_tools_worker, category),
                        thread=True, exclusive=False)

    def _mcp_tools_worker(self, category=None):
        from core import mcp
        try:
            servers = mcp.manager().load_servers()
        except Exception as error:
            log_error("mcp tools worker", error)
            servers = {}
        lines = ["MCP TOOLS", ""]
        if not servers:
            lines.append("No MCP servers configured.")
            lines.append("Copy mcp.json.example to mcp.json and add one.")
        else:
            for name, spec in (servers or {}).items():
                if not isinstance(spec, dict):
                    lines.append(f"{name}: ERROR - config must be an object")
                    continue
                if spec.get("enabled", True) is False:
                    lines.append(f"{name}: OFF")
                    lines.append("")
                    continue
                try:
                    tools = mcp.manager().tools_for(str(name))
                except Exception as error:
                    lines.append(f"{name}: ERROR - {error}")
                    lines.append("")
                    continue
                lines.append(f"{name}: {len(tools)} tools")
                for tool in tools:
                    lines.append(f"  - {tool}")
                if not tools:
                    lines.append("  (no tools)")
                lines.append("")
        lines.append("Tip: /mcp tools <name> in chat shows one server.")
        body = "\\n".join(lines).rstrip()
        def _show():
            self._push_info("MCP TOOLS", body,
                            "Commands > MCP > Tools", category)
        self._ui_call(_show)

    def show_model_menu(self, category=None):
        """The same model list as before, with the current model marked."""
        items = []
        current = self.model_used or self.state["config"].get("model")
        for provider, models in catalog(self.state["config"]):
            for model in models:
                text = f"{provider} | {model}"
                if model == current:
                    text = "* " + text
                items.append((text, (provider, model)))
        menu = ListMenuScreen(items, breadcrumb="Commands > Model > Switch model")
        menu.TITLE = "SWITCH MODEL"
        self.push_screen(menu, partial(self._model_menu_result, category))

    def show_session_menu(self, category=None):
        self.push_screen(SessionSwitchScreen(memory.list_sessions(),
                                             breadcrumb="Commands > Session > Switch session"),
                         partial(self._session_menu_result, category))

    def _session_menu_result(self, category, result):
        if isinstance(result, dict) and result.get("action") == "back":
            self._menu_back_to(category)
            return
        if isinstance(result, dict) and result.get("action") == "select":
            number = result.get("value")
            if number:
                self.switch_session(int(number))
            self._menu_back_to(category)

    def show_open_folder(self, category=None):
        self.push_screen(TextInputScreen("Folder path (relative to workspace)"),
                         partial(self._open_folder_result, category))

    def _open_folder_result(self, category, path):
        if path and str(path).strip():
            self.change_workspace(str(path).strip())
        self._menu_back_to(category)

    def show_recent_folders(self, category=None):
        recent = workspace.load_recent()
        if not recent:
            self._push_info("RECENT FOLDERS", "No recent folders yet.",
                            "Commands > Files > Recent folders", category)
            return
        menu = ListMenuScreen([(path, path) for path in recent],
                              breadcrumb="Commands > Files > Recent folders")
        menu.TITLE = "RECENT FOLDERS"
        self.push_screen(menu, partial(self._recent_folders_result, category))

    def show_reset_usage(self, category=None):
        self.push_screen(ConfirmScreen("Reset today's API usage?"),
                         partial(self._reset_usage_result, category))

    def _reset_usage_result(self, category, yes):
        if yes:
            memory.reset_usage()
            self._status_line("Usage reset.")
            self.refresh_sidebar()
        self._menu_back_to(category)

    def show_theme_menu(self, category=None):
        items = [(f"{number}. {theme['name']}", theme["name"])
                 for number, theme in enumerate(THEMES, 1)]
        menu = ListMenuScreen(items, breadcrumb="Commands > UI & Theme > Theme")
        menu.TITLE = "SWITCH THEME"
        self.push_screen(menu, partial(self._theme_result, category))

    def _theme_result(self, category, result):
        if isinstance(result, dict) and result.get("action") == "back":
            self._menu_back_to(category)
            return
        if isinstance(result, dict) and result.get("action") == "select":
            name = result.get("value")
            if name:
                self.apply_theme(name, save=True)
                self._status_line(f"Theme: {name}")
            self._menu_back_to(category)

    # ---- EXPOSURE.md behavior ---------------------------------------------------

    def open_behavior_file(self):
        """Open EXPOSURE.md in the system editor (created if missing)."""
        file = behavior.ensure_template()
        self._status_line(f"EXPOSURE.md: {file}")
        try:
            if os.name == "nt":
                os.startfile(file)  # type: ignore[attr-defined]
            else:
                self._status_line("Open it with your editor: " + file)
        except OSError as error:
            self._status_line(f"ERROR: {error}")

    def reload_behavior(self):
        behavior.load(force=True)
        self.refresh_sidebar()
        self._status_line("Behavior reloaded: " + behavior.summary())

    def toggle_behavior(self, key):
        value = behavior.toggle(key)
        if value is None:
            self._status_line("ERROR: could not write EXPOSURE.md")
            return
        label = key.replace("_", " ").upper()
        message = f"{label} {'ON' if value else 'OFF'}"
        self._status_line(message)
        self.notify(message)  # toast
        self.refresh_sidebar()


    def _model_menu_result(self, category, result):
        if isinstance(result, dict) and result.get("action") == "back":
            self._menu_back_to(category)
            return
        if isinstance(result, dict) and result.get("action") == "select":
            value = result.get("value")
            if value == "__auto__":
                set_last_provider(None)
                if hasattr(openrouter, "reset_auto"):
                    openrouter.reset_auto()
                else:
                    openrouter.last_auto = None
                self.state["config"].pop("manual_lock", None)
                save_config(self.state["config"])
                self.model_used = "auto"
                terminal.set_model("auto")
                self._status_line("Model: auto")
                self.refresh_sidebar()
            elif value:
                # value is (provider, model)
                if isinstance(value, (tuple, list)) and len(value) == 2:
                    self.select_model(value)
            self._menu_back_to(category)

    def _recent_folders_result(self, category, result):
        if isinstance(result, dict) and result.get("action") == "back":
            self._menu_back_to(category)
            return
        if isinstance(result, dict) and result.get("action") == "select":
            path = result.get("value")
            if path:
                self.change_workspace(path)
            self._menu_back_to(category)
    def show_personality_menu(self, category=None):
        """List every .md file in personalities/ (new files appear here)."""
        items = [(personality.display(name), name) for name in personality.names()]
        if not items:
            self._status_line("No personality files in personalities/")
            self._menu_back_to(category)
            return
        menu = ListMenuScreen(items, breadcrumb="Commands > UI & Theme > Personality")
        menu.TITLE = "SWITCH PERSONALITY"
        self.push_screen(menu, partial(self._personality_result, category))

    def _personality_result(self, name):
        if not name:
            return
        if not behavior.set_personality(name):
            self._status_line("ERROR: could not write EXPOSURE.md")
            return
        message = "PERSONALITY " + personality.display(name).upper()
        self._status_line(message)
        self.notify(message)
        self.refresh_sidebar()

    def apply_theme(self, name, save=False):
        """Apply one theme. Only called at start and when the user picks one."""
        theme = find_theme(name)
        self.theme_name = theme["name"]
        self.theme_accent = theme["accent"]
        self.theme_text = theme["text"]
        self.theme_grey = theme["grey"]
        self.theme_bg = theme["bg"]
        for item in THEMES:
            self.set_class(item["css"] == theme["css"], item["css"])
        command_palette.SELECTED = Style(color=theme["bg"],
                                         bgcolor=theme["accent"], bold=True)
        if save:
            self.state["config"]["theme"] = theme["name"]
            save_config(self.state["config"])
        for screen in list(self.screen_stack):
            if isinstance(screen, SessionScreen):
                screen.load_history()
                screen.refresh_sidebar()
                screen.refresh_mode()
                screen.refresh_input_status()
                screen.refresh_input_accent()
            elif isinstance(screen, HomeScreen):
                try:
                    screen.query_one("#home-mode", Static).update(self.mode_text)
                except Exception:
                    pass

    def settings_text(self):
        config = self.state["config"]
        key_set = bool(os.environ.get("OPENROUTER_API_KEY", "").strip())
        return (
            f"Project folder: {get_root()}\n"
            f"Model: {config.get('model', '?')}\n"
            f"OpenRouter key: {'set' if key_set else 'missing'}\n"
            f"Max history: {config.get('max_history', 30)}\n"
            f"Max rounds: {config.get('max_rounds', 6)}\n"
            f"Timeout: {config.get('timeout', 60)}s\n"
            f"Theme: {self.theme_name}\n"
            f"Version: {read_local_version()}\n"
            f"Permission: {permissions.mode()}\n"
            f"Project memory: {len(project_memory.load())} notes\n"
            f"Config: {os.path.join(BASE_DIR, 'config.json')}"
        )

    def status_text(self):
        session = memory.active_session()
        key_set = bool(os.environ.get("OPENROUTER_API_KEY", "").strip())
        return (
            f"Session: {memory.session_name()}\n"
            f"Messages: {len(session.get('messages', []))}\n"
            f"Context tokens: {terminal.token_count()}\n"
            f"Model: {self.model_used}\n"
            f"Brain: {self.brain_name}\n"
            f"Provider order: Groq > Cloudflare > OpenRouter\n"
            f"OpenRouter key: {'set' if key_set else 'missing'}\n"
            f"Folder: {get_root()}\n"
            f"Mode: {self.mode.upper()}\n"
            f"Agent mode: {'on' if self.agent else 'off'}\n"
            f"Auto model: {self.auto_line}\n"
            f"Theme: {self.theme_name}\n"
            f"Version: {read_local_version()}\n"
            f"Behavior: {behavior.summary()}\n"
            f"Permission: {permissions.mode()}\n"
            f"Project memory: {len(project_memory.load())} notes\n"
            f"EXPOSURE.md: {behavior.path()}"
        )

    def _route_slash(self, text):
        parts = text[1:].split(maxsplit=1)
        name = parts[0].lower() if parts else ""
        arg = parts[1] if len(parts) > 1 else ""

        if name in ("exit", "quit"):
            self._ui_call(self.exit)
            return
        if name == "help":
            self._ui_call(self.push_screen, InfoScreen("HELP", self.help_text()))
            return
        if name == "model":
            self._ui_call(self.show_model_menu)
            return
        if name == "sessions":
            self._ui_call(self.show_session_menu)
            return
        if name == "new":
            self._ui_call(self.new_session, arg.strip() or None)
            return
        if name == "switch" and arg.strip().isdigit():
            self._ui_call(self.switch_session, int(arg.strip()))
            return
        if name in ("image", "img"):
            self._image_message(arg)
            return
        if name == "update":
            self._update_inline(None)
            return
        if name == "screenshot":
            self._screenshot_message(arg)
            return
        if name == "clear":
            router.route(text, self.state)
            self._ui_call(self.clear_chat)
            return
        router.route(text, self.state)
        self.folder = get_root()
        self.state["workspace"] = self.folder
        self._ui_call(self._refresh_workspace_now)
        self._ui_call(self._refresh_tab_names)
        self._ui_call(self._refresh_sidebar_now)

    def _image_message(self, arg):
        """Slash /image <path> [question] sends a local image to the vision model."""
        parts = str(arg or "").split(maxsplit=1)
        path = image_path(parts[0]) if parts else None
        if path is None:
            self._ui_call(self._status_line,
                          "ERROR: Usage /image <path.png> [question]")
            return
        question = parts[1].strip() if len(parts) > 1 else \
            "Read this image and tell me what matters."
        self._send_image_now(question, [path])

    def _screenshot_message(self, arg):
        """Slash /screenshot [code|question] captures the screen for the AI."""
        instruction = str(arg or "").strip()
        try:
            path = screenshot.capture()
        except Exception as error:
            self._ui_call(self._status_line, f"ERROR: {error}")
            return
        self._ui_call(self._status_line, f"Screenshot: {path}")
        if instruction.lower().startswith("code"):
            rest = instruction[4:].strip()
            instruction = ("Turn this UI screenshot into code. Rebuild the "
                           "layout, colors and text you see." +
                           (" " + rest if rest else ""))
        elif not instruction:
            instruction = "Describe this screenshot and any problem you see."
        self._send_image_now(instruction, [path])

    def _send_image_now(self, text, images):
        self._prepare_model(text, images)
        model = self.state["config"].get("model") or self.model_used
        if not model_select.supports_vision(model):
            self._ui_call(self._status_line,
                          f"ERROR: {model} cannot see images. "
                          "Switch to a vision model.")
            return
        brain.reply(text, self.state, mode=self.mode, agent=self.agent,
                    on_delta=terminal.delta, images=images)

    # ---- messages ---------------------------------------------------------------

    def send_message(self, text, images=None):
        if self.busy:
            self._status_line("Already working. Wait for the current answer.")
            return
        self.busy = True
        shown = text + ("  [image]" if images else "")
        self._append_user(shown)
        self._interrupted = False
        worker = self.run_worker(partial(self._process_message, text, images),
                                 thread=True, exclusive=True, exit_on_error=False)
        self._message_worker = worker
        return worker

    def _process_message(self, text, images=None):
        try:
            self._ui_call(self._start_thinking, "THINKING...")
            if text.startswith("/"):
                self._route_slash(text)
            else:
                self._prepare_model(text, images)
                if images:
                    model = self.state["config"].get("model") or self.model_used
                    if not model_select.supports_vision(model):
                        self._ui_call(
                            self._status_line,
                            f"ERROR: {model} cannot see images. "
                            "Switch to a vision model.")
                        return
                auto_name = memory.auto_name_session(text)
                if auto_name:
                    terminal.set_session(auto_name)
                    self._ui_call(self._refresh_tab_names)
                if self.agent:
                    self._steps_seen = set()
                    self._last_run_failed = False
                    self._ui_call(self._add_agent_step, "PLAN", "agent task")
                brain.reply(text, self.state, mode=self.mode, agent=self.agent,
                            on_delta=terminal.delta, images=images)
                if self.agent:
                    self._auto_fix()
        except Exception as error:
            log_error("textual ui", error)
            self._ui_call(self._status_line, f"ERROR: {error}")
        finally:
            self._ui_call(self._finish_message)

    def _auto_fix(self):
        """Test failed: ask the AI to read the error, fix and run again (max 3)."""
        if not behavior.auto_fix():
            self._ui_call(self._add_agent_step, "DONE", "auto fix off")
            return
        loops = 0
        while self._last_run_failed and loops < 3:
            loops += 1
            self._last_run_failed = False
            self._ui_call(self._status_line, f"AUTO FIX loop {loops}/3")
            brain.reply(
                "The last command or test failed. Read the error output above, "
                "fix the code, then run the test again.",
                self.state, mode=self.mode, agent=True)
        if self._last_run_failed:
            self._ui_call(self._status_line,
                          "Stopped after 3 fix loops. The test still fails.")
        self._ui_call(self._add_agent_step, "DONE", "finished")

    def _finish_message(self):
        self.busy = False
        self._message_worker = None
        interrupted = self._interrupted
        self._interrupted = False
        self._stop_thinking()
        if interrupted:
            # Keep the partial reply already streamed into the chat; do not
            # add a duplicate assistant turn for a late provider reply.
            screen = self._session_screen()
            if screen:
                screen.stop_thinking()
                screen.show_esc_hint(False)
                try:
                    screen.query_one("#session-input", Input).focus()
                except Exception:
                    pass
            return
        if self._vision_restore:
            provider, model = self._vision_restore
            self._vision_restore = None
            if provider is not None:
                self.state["config"]["provider"] = provider
            if model is not None:
                self.state["config"]["model"] = model
            set_last_provider("" if str(provider or "").upper() in ("", "AUTO")
                              else str(provider))
            terminal.set_model(model or self.model_used)
        self.refresh_sidebar()
        self._refresh_input_status()
        screen = self._session_screen()
        if screen:
            try:
                screen.query_one("#session-input", Input).focus()
            except Exception:
                pass

    def action_interrupt(self):
        """Esc while the AI is thinking/streaming: cancel the request, keep
        the partial reply, show "Interrupted", return focus to the input."""
        worker = self._message_worker
        if worker is not None and not getattr(worker, "cancelled", False):
            try:
                worker.cancel()
            except Exception:
                pass
        self._interrupted = True
        self.busy = False
        screen = self._session_screen()
        if screen:
            screen.stop_thinking()
            screen.show_esc_hint(False)
            partial = str(self._stream_text or "").strip()
            if partial:
                try:
                    screen.add_message("EXPOSURE", partial)
                except Exception:
                    pass
            self._stream_text = ""
            try:
                screen.query_one("#session-input", Input).focus()
            except Exception:
                pass



class TextualSink:
    """Terminal output goes here instead of stdout while the Textual app runs."""

    def __init__(self, app):
        self.app = app

    # ---- plain output -----------------------------------------------------------
    def write(self, text):
        """Every terminal line: strip colors and put it in the chat pane."""
        text = ANSI_RE.sub("", str(text))
        if "Command ended with exit code" in text:
            self.app._last_run_failed = True
        elif "Done (exit code 0)" in text:
            self.app._last_run_failed = False
        for line in text.splitlines():
            if line.strip():
                self.app._ui_call(self.app._status_line, line)

    def action(self, text):
        """Tool lines also drive the task status and the agent checklist."""
        self.app._action(text)

    def user(self, text):
        self.app._ui_call(self.app._append_user, text)

    def ai(self, text):
        self.app._ui_call(self.app._append_assistant, text)

    def delta(self, text):
        self.app._ui_call(self.app._append_delta, text)

    def stream_done(self, text):
        self.app._ui_call(self.app._append_assistant, text)

    # ---- chrome and input -------------------------------------------------------
    def clear_screen(self):
        return None

    def set_model(self, name):
        self.app._set_model(name)

    def set_session(self, name):
        self.app._set_session(name)

    def thinking(self, label="thinking..."):
        return self.app._thinking(label)

    def ask_yes_no(self, question):
        return self.app._ask_yes_no(question)

    def ask_text(self, label):
        return self.app._ask_text(label)

    def prompt(self):
        return ""


def run_app(config=None, folder=None):
    """Start the Textual interface."""
    ExposureApp(config=config, folder=folder).run()
