"""Screen 1: HOME - logo, input and build line."""
from textual import on
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Input, Static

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


class HomeScreen(Screen):
    """Home screen: centered logo and prompt."""

    def compose(self):
        with Vertical(classes="home-wrap"):
            yield Static(LOGO, classes="logo")
            with Horizontal(classes="home-center"):
                yield Input(
                    placeholder="Ask anything...",
                    id="home-input",
                    classes="home-input",
                )
            yield Static(
                "Version: Alpha | GitHub: khai88078-byte",
                classes="home-build")

        with Horizontal(classes="footer"):
            yield Static(self.app.footer_text, classes="footer-left")
            yield Static("", id="home-mode", classes="footer-mode")
            yield Static("ctrl+p commands", classes="footer-right")

    def on_mount(self):
        self.query_one("#home-input", Input).focus()
        self.query_one("#home-mode", Static).update(self.app.mode_text)
        self._fit_logo(self.app.size)

    def on_resize(self, event):
        self._fit_logo(event.size)

    def _fit_logo(self, size):
        """Use the big logo when it fits, one line when the screen is small."""
        compact = size.width < 66 or size.height < 22
        self.query_one(".logo", Static).update(COMPACT_LOGO if compact else LOGO)

    @on(Input.Submitted, "#home-input")
    def _submit(self, event):
        text = event.value.strip()
        if text:
            self.app.open_chat(text)
