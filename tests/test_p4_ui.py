"""P4 UI: palette actions, permission cycle, status text and theme colors."""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import isolated_memory  # noqa: E402


def content_text(widget):
    content = getattr(widget, "content", "")
    return content.plain if hasattr(content, "plain") else str(content)


async def ui_test(folder):
    from core import load_config, permissions
    from ui.app import ExposureApp
    from ui.command_palette import CommandPaletteScreen
    from ui.session_screen import SessionScreen

    permissions._mode = None
    permissions.set_mode("ask")
    cfg = load_config()
    cfg["theme"] = "Tokyo Night"
    app = ExposureApp(cfg, folder)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        items = dict((key, label) for label, key in app.palette_items())
        for key in ("permission", "run_tests", "lint", "secrets", "index",
                    "memory", "model", "help"):
            assert key in items, items
        assert items["permission"] == "Permission: ASK", items["permission"]

        # Ctrl+P opens the palette (unchanged binding)
        await pilot.press("ctrl+p")
        await pilot.pause()
        assert isinstance(app.screen, CommandPaletteScreen)
        body = "\n".join(content_text(row)
                         for row in app.screen.query("#palette-list ClickRow"))
        assert "Permission: ASK" in body, body
        await pilot.press("escape")
        await pilot.pause()

        # Permission toggle cycles ask -> read -> full -> ask
        labels = app._palette_toggle("permission")
        assert permissions.mode() == "read"
        assert "Permission: READ" in [label for label, _ in labels]
        app._palette_toggle("permission")
        assert permissions.mode() == "full"
        app._palette_toggle("permission")
        assert permissions.mode() == "ask"

        assert "Permission: ask" in app.settings_text()
        assert "Project memory:" in app.settings_text()
        assert "Permission: ask" in app.status_text()

        app.push_screen(SessionScreen())
        await pilot.pause()
        screen = app._session_screen()
        app.theme_accent = "#ffaa00"
        app.theme_text = "#cfe8ff"
        screen.add_status("LINT clean.py")
        screen.add_status("plain note")
        log = screen.query_one("#chat-log")
        styles = [str(seg.style) for strip in log.lines
                  for seg in getattr(strip, "_segments", [])]
        assert "#ffaa00" in styles, styles
        assert "#cfe8ff" in styles, styles

        # Model menu stays a simple PROVIDER | model list with * only
        app.show_model_menu()
        await pilot.pause()
        menu = app.screen
        body = "\n".join(content_text(row)
                         for row in menu.query("#list-items ClickRow"))
        assert " | " in body and "* " in body
        assert "VISION" not in body and "INFO" not in body


def main():
    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        workspace = os.path.join(folder, "work")
        os.makedirs(workspace)
        asyncio.run(ui_test(workspace))
    print("P4 UI PASS")


if __name__ == "__main__":
    main()
