"""UI upgrade: Tokyo Night default, clickable buttons and command context."""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import isolated_memory  # noqa: E402


async def run():
    from textual.widgets import Static

    from core import behavior, load_config
    from ui import app as app_module
    from ui.app import ExposureApp
    from ui.command_palette import (
        CommandPaletteScreen,
        ConfirmScreen,
        InfoScreen,
        ListMenuScreen,
    )
    from ui.session_screen import SessionScreen

    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        workspace = os.path.join(folder, "work")
        os.makedirs(workspace)
        app_module.save_config = lambda cfg: None
        cfg = load_config()
        cfg["theme"] = "Tokyo Night"
        app = ExposureApp(cfg, workspace)
        assert app.theme_name == "Tokyo Night", app.theme_name

        async with app.run_test(size=(140, 45)) as pilot:
            await pilot.pause()
            home = app.screen
            help_text = str(home.query_one(".home-help", Static).content)
            assert "No IT skills needed" not in help_text, help_text
            logo = home.query_one(".logo", Static)
            frames = {tuple((span.start, span.end, str(span.style))
                            for span in logo.content.spans)}
            for _ in range(6):
                await pilot.pause(0.16)
                frames.add(tuple((span.start, span.end, str(span.style))
                                 for span in logo.content.spans))
            assert len(frames) > 1, "logo should animate"
            print("PROOF logo letter animation: PASS")
            quick = {str(button.content): button
                     for button in app.screen.query(".quick-btn")}
            assert {"Commands", "MCP", "Models", "Themes", "Help"} <= set(quick)
            await pilot.click(quick["MCP"])
            await pilot.pause()
            palette = app.screen
            assert isinstance(palette, CommandPaletteScreen), palette
            assert palette._detail_key == "mcp"
            body = str(palette.query_one("#palette-detail-body", Static).content)
            assert "HOW TO USE" in body and "/mcp" in body, body[:200]
            print("PROOF home quick button + MCP context: PASS")

            close = [b for b in palette.query("#palette-actions .cmd-btn")
                     if "Close" in str(b.content)][0]
            await pilot.click(close)
            await pilot.pause()
            assert not isinstance(app.screen, CommandPaletteScreen)

            app.action_commands()
            await pilot.pause()
            palette = app.screen
            before = behavior.guardrail()
            await pilot.click(palette._rows["guardrail"])
            await pilot.pause()
            assert "CURRENT STATE" in str(
                palette.query_one("#palette-detail-body", Static).content)
            assert behavior.guardrail() == before
            flip = palette.query("#palette-actions .cmd-btn")[0]
            assert "Turn" in str(flip.content)
            await pilot.click(flip)
            await pilot.pause()
            assert behavior.guardrail() != before
            behavior.toggle("guardrail")
            print("PROOF clickable toggle with context: PASS")

            search = palette.query_one("#palette-search")
            search.value = "zzzz"
            await pilot.pause()
            assert not palette._visible
            search.value = ""
            await pilot.pause()
            assert palette._visible
            await pilot.press("escape")
            await pilot.pause()

            app.action_commands()
            await pilot.pause()
            palette = app.screen
            await pilot.click(palette._rows["settings"])
            await pilot.pause()
            run_button = palette.query("#palette-actions .cmd-btn")[0]
            await pilot.click(run_button)
            await pilot.pause()
            assert isinstance(app.screen, InfoScreen), app.screen
            assert "Project folder" in str(app.screen.body_text)
            await pilot.click(app.screen.query(".cmd-btn")[-1])
            await pilot.pause()
            assert not isinstance(app.screen, InfoScreen)
            print("PROOF command context action button: PASS")

            app.push_screen(SessionScreen())
            await pilot.pause()
            app.show_theme_menu()
            await pilot.pause()
            menu = app.screen
            assert isinstance(menu, ListMenuScreen), menu
            index = next(i for i, (label, _value) in enumerate(menu.items)
                         if label.endswith("Tokyo Night"))
            await pilot.click(menu._rows[index])
            await pilot.pause()
            assert app.theme_name == "Tokyo Night"
            assert not isinstance(app.screen, ListMenuScreen)
            print("PROOF clickable list menu: PASS")

            answers = []
            app.push_screen(ConfirmScreen("Proceed?"),
                            lambda value: answers.append(value))
            await pilot.pause()
            await pilot.click(app.screen.query(".cmd-btn")[0])
            await pilot.pause()
            assert answers == [True], answers
            print("PROOF clickable confirm buttons: PASS")

            session = app._session_screen()
            field = session.query_one("#session-input")
            field.value = "/"
            await pilot.pause()
            assert session.slash_visible
            row = next(i for i, (name, _text) in enumerate(session.slash_items)
                       if name == "/new")
            await pilot.click(session.query_one("#slash-menu"),
                              offset=(2, row))
            await pilot.pause()
            assert field.value == "/new ", repr(field.value)
            print("PROOF clickable slash command: PASS")


def test_ui_upgrade():
    asyncio.run(run())


def main():
    test_ui_upgrade()
    print("UI UPGRADE PASS")


if __name__ == "__main__":
    main()
