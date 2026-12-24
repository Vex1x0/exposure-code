"""Screen 1: HOME - logo, input, quick buttons and build line."""
from functools import partial

from rich.text import Text
from textual import on
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Input, Static

from ui.command_palette import ClickRow

LOGO = """\
███████╗██╗  ██╗██████╗  ██████╗ ███████╗██╗   ██╗██████╗ ███████╗
██╔════╝╚██╗██╔╝██╔══██╗██╔═══██╗██╔════╝██║   ██║██╔══██╗██╔════╝
█████╗   ╚███╔╝ ██████╔╝██║   ██║███████╗██║   ██║██████╔╝█████╗
██╔══╝   ██╔██╗ ██╔═══╝ ██║   ██║╚════██║██║   ██║██╔══██╗██╔══╝
███████╗██╔╝ ██╗██║     ╚██████╔╝███████║╚██████╔╝██║  ██║███████╗
╚══════╝╚═╝  ╚═╝╚═╝      ╚═════╝ ╚══════╝ ╚═════╝ ╚═╝  ╚═╝╚══════╝
 ██████╗ ██████╗ ██████╗ ███████╗
██╔════╝██╔═══██╗██╔══██╗██╔════╝
██║     ██║   ██║██║  ██║█████╗
██║     ██║   ██║██║  ██║██╔══╝
╚██████╗╚██████╔╝██████╔╝███████╗
 ╚═════╝ ╚═════╝ ╚═════╝ ╚══════╝
"""

COMPACT_LOGO = "EXPOSURE CODE"

QUICK_BUTTONS = (
    ("Commands", None),
    ("MCP", "mcp"),
    ("Models", "model"),
    ("Themes", "theme"),
    ("Help", "help"),
)

LOGO_FRAME_SECONDS = 0.14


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


class HomeScreen(Screen):
    """Home screen: centered logo, friendly prompt and clickable buttons."""

    def compose(self):
        with Vertical(classes="home-wrap"):
            yield Static(LOGO, classes="logo")
            yield Static(
                "Your friendly AI coding assistant",
                classes="home-tagline")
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
            yield Static(
                "Version: Alpha | GitHub: khai88078-byte",
                classes="home-build")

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
        self._logo_source = LOGO
        self._logo_step = 0
        self._logo_timer = None
        self.query_one("#home-input", Input).focus()
        self.query_one("#home-mode", Static).update(self.app.mode_text)
        self._fit_logo(self.app.size)
        self._start_logo_animation()

    def on_resize(self, event):
        self._fit_logo(event.size)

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
        """Use the big logo when it fits, one line when the screen is small."""
        compact = size.width < 66 or size.height < 22
        self._logo_source = COMPACT_LOGO if compact else LOGO
        self._render_logo()

    def _render_logo(self):
        """Light shimmer sweeping across the logo letters."""
        source = getattr(self, "_logo_source", LOGO)
        lines = source.splitlines() or [source]
        width = max(len(line) for line in lines)
        span = 8 if len(lines) > 1 else 4
        head = (self._logo_step % (width + span * 2)) - span
        accent = _rgb(getattr(self.app, "theme_accent", "#7aa2f7"),
                      (122, 162, 247))
        glow = _rgb(getattr(self.app, "theme_text", "#c0caf5"),
                    (192, 202, 245))
        shades = [_mix(accent, glow, 1 - distance / span)
                  for distance in range(span)]
        base_style = "bold #%02x%02x%02x" % accent
        out = Text()
        for row, line in enumerate(lines):
            wave = head - row * 2 if len(lines) > 1 else head
            for col, char in enumerate(line):
                if char == " ":
                    out.append(char)
                    continue
                distance = abs(col - wave)
                if distance < span:
                    out.append(char, style=f"bold {shades[distance]}")
                else:
                    out.append(char, style=base_style)
            if row < len(lines) - 1:
                out.append("\n")
        self.query_one(".logo", Static).update(out)

    @on(Input.Submitted, "#home-input")
    def _submit(self, event):
        text = event.value.strip()
        if text:
            self.app.open_chat(text)
