"""Screen 1: HOME - logo, input, quick buttons and build line."""
import os
from functools import partial

from rich.text import Text
from textual import on
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Input, Static

from ui.command_palette import ClickRow

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGO_FILE = os.path.join(ROOT, "assets", "logo.txt")
FALLBACK_LOGO = "VEX CLI"
SUBTITLE = "Your friendly AI coding assistant"

QUICK_BUTTONS = (
    ("Commands", None),
    ("MCP", "mcp"),
    ("Models", "model"),
    ("Themes", "theme"),
    ("Help", "help"),
)

# Gentle shimmer, low CPU.
LOGO_FRAME_SECONDS = 0.22


def load_logo_lines(width=None, path=LOGO_FILE):
    """Load custom ASCII logo, preserving spaces exactly."""
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            raw = f.read()
    except Exception:
        return [FALLBACK_LOGO]
    if not raw.strip():
        return [FALLBACK_LOGO]
    raw = raw.replace("\r\n", "\n").replace("\r", "\n")
    if raw.endswith("\n"):
        raw = raw[:-1]
    lines = raw.split("\n")
    if not lines or all(line == "" for line in lines):
        return [FALLBACK_LOGO]
    max_width = max((len(line) for line in lines), default=0)
    if width and max_width > max(10, width - 2):
        return [FALLBACK_LOGO]
    return lines


# VEX side stays neutral grey regardless of theme (CLI follows theme).
VEX_START = (214, 218, 226)
VEX_END = (150, 156, 168)


def _rgb(color, fallback):
    """Hex color as (r, g, b), using fallback for anything unparsable."""
    text = str(color or "").strip()
    if len(text) == 7 and text.startswith("#"):
        try:
            return tuple(int(text[i:i + 2], 16) for i in (1, 3, 5))
        except ValueError:
            pass
    return fallback


def _mix(start, end, amount):
    channels = (round(a + (b - a) * amount) for a, b in zip(start, end))
    return "#%02x%02x%02x" % tuple(max(0, min(255, c)) for c in channels)


def logo_split(lines):
    """Find split column between VEX (left, fixed) and CLI (right, themed)."""
    if not lines:
        return None
    width = max((len(line) for line in lines), default=0)
    if width < 4:
        return None
    blank = [all((i >= len(line) or line[i] == " ") for line in lines)
             for i in range(width)]
    best_start = best_end = 0
    start = None
    for i, is_blank in enumerate(blank + [False]):
        if is_blank and start is None:
            start = i
        elif not is_blank and start is not None:
            if i - start > best_end - best_start:
                best_start, best_end = start, i
            start = None
    if best_end - best_start >= 3:
        return best_start
    # Fallback one-line logo: "VEX CLI"
    if len(lines) == 1 and lines[0].startswith("VEX "):
        return 3
    return None


class HomeScreen(Screen):
    """Home screen: centered logo, friendly prompt and clickable buttons."""

    def compose(self):
        with Vertical(classes="home-wrap"):
            yield Static("", id="home-logo", classes="logo")
            yield Static(SUBTITLE, classes="home-tagline")
            with Horizontal(classes="home-center"):
                yield Input(
                    placeholder="Type what you want to do in plain words...",
                    id="home-input",
                    classes="home-input",
                )
            yield Static(
                "Type a message and press Enter, or click a button.",
                classes="home-help")
            with Horizontal(classes="quick-row"):
                for label, key in QUICK_BUTTONS:
                    yield ClickRow(
                        label,
                        classes="quick-btn",
                        on_click=partial(self._open_commands, key),
                    )
            yield Static("", id="home-build", classes="home-build")

        with Horizontal(classes="footer"):
            yield Static(self.app.footer_text, classes="footer-left")
            yield Static("", id="home-mode", classes="footer-mode")
            yield ClickRow(
                "Commands  ctrl+p",
                id="home-commands",
                classes="footer-right footer-link",
                on_click=self.app.action_commands,
            )

    def _open_commands(self, key=None):
        self.app.open_commands_context(key)

    def on_mount(self):
        self._logo_step = 0
        self._logo_timer = None
        self._logo_source = [FALLBACK_LOGO]
        self.query_one("#home-input", Input).focus()
        self.query_one("#home-mode", Static).update(self.app.mode_text)
        self._fit_logo(self.app.size)
        self._start_logo_animation()
        self._init_build_line()

    def on_resize(self, event):
        self._fit_logo(event.size)
        self._hide_update_line = self._small_terminal()
        self._refresh_build_line()

    def _init_build_line(self):
        """Version (central source) + background update status, centered dim."""
        from core.updater import read_local_version
        try:
            self._version = str(read_local_version() or "").strip()
        except Exception:
            self._version = ""
        self._update_status = "Checking for updates..."
        self._hide_update_line = self._small_terminal()
        self._refresh_build_line()
        # Background check never blocks startup; offline/fail hides line 2.
        self.app.run_worker(self._check_update, thread=True, exclusive=False)

    def _small_terminal(self):
        size = self.app.size
        return bool(size and size.width < 60)

    def _check_update(self):
        """Background version check. Never raises; offline hides line 2."""
        try:
            from core.updater import check_for_update
            result = check_for_update()
        except Exception:
            result = None
        try:
            if not result or not result.get("ok"):
                self._update_status = ""
            elif result.get("update_available"):
                self._update_status = "Update available: " + str(
                    result.get("latest") or "")
            else:
                self._update_status = "You are on the latest version"
        except Exception:
            self._update_status = ""
        self.app.call_from_thread(self._refresh_build_line)

    def _refresh_build_line(self):
        try:
            widget = self.query_one("#home-build", Static)
        except Exception:
            return
        lines = ["Alpha " + self._version] if self._version else ["Alpha 1.3"]
        if not self._hide_update_line and self._update_status:
            lines.append(self._update_status)
        widget.update("\n".join(lines))

    def on_screen_suspend(self):
        self._stop_logo_animation()

    def on_screen_resume(self):
        self._start_logo_animation()

    def on_unmount(self):
        self._stop_logo_animation()

    def _start_logo_animation(self):
        if self._logo_timer is None:
            self._logo_timer = self.set_interval(
                LOGO_FRAME_SECONDS, self._tick_logo)

    def _stop_logo_animation(self):
        if self._logo_timer is not None:
            self._logo_timer.stop()
            self._logo_timer = None

    def _tick_logo(self):
        self._logo_step = (self._logo_step + 1) % 4096
        self._render_logo()

    def _fit_logo(self, size):
        """Use the custom logo when it fits, one line when the screen is small."""
        width = max(10, (size.width or 80) - 4)
        lines = load_logo_lines(width=width)
        compact = size.width < 40 or size.height < (len(lines) + 10)
        self._logo_source = [FALLBACK_LOGO] if compact else lines
        self._render_logo()

    def _render_logo(self):
        """Light shimmer sweeping across the logo letters (low CPU)."""
        source = getattr(self, "_logo_source", [FALLBACK_LOGO])
        lines = source or [FALLBACK_LOGO]
        width = max((len(line) for line in lines), default=1)
        span = 7 if len(lines) > 1 else 4
        head = (self._logo_step % (width + span * 2)) - span
        split = logo_split(lines)
        accent = _rgb(getattr(self.app, "theme_accent", "#7aa2f7"),
                      (122, 162, 247))
        glow = _rgb(getattr(self.app, "theme_text", "#c0caf5"),
                    (192, 202, 245))
        theme_shades = [_mix(accent, glow, 1 - distance / max(1, span))
                        for distance in range(span)]
        vex_shades = [_mix(VEX_START, VEX_END, 1 - distance / max(1, span))
                      for distance in range(span)]
        theme_base = "bold #%02x%02x%02x" % accent
        vex_base = "bold " + _mix(VEX_START, VEX_END, 0.25)
        out = Text()
        for row, line in enumerate(lines):
            wave = head - row if len(lines) > 1 else head
            for col, char in enumerate(line):
                if char == " ":
                    out.append(char)  # preserve spaces exactly
                    continue
                is_vex = split is not None and col < split
                shades = vex_shades if is_vex else theme_shades
                base_style = vex_base if is_vex else theme_base
                distance = abs(col - wave)
                if distance < span:
                    out.append(char, style=f"bold {shades[distance]}")
                else:
                    out.append(char, style=base_style)
            if row < len(lines) - 1:
                out.append("\n")
        self.query_one("#home-logo", Static).update(out)

    @on(Input.Submitted, "#home-input")
    def _submit(self, event):
        text = event.value.strip()
        if text:
            self.app.open_chat(text)
