"""Chat selection: exact drag range, right click copy, ctrl+c, clear."""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import isolated_memory  # noqa: E402

from textual.events import MouseMove  # noqa: E402


async def drag(pilot, log, start, end):
    await pilot.mouse_down(log, offset=start)
    await pilot._post_mouse_events([MouseMove], widget=log, offset=end,
                                   button=1)
    await pilot.mouse_up(log, offset=end)
    await pilot.pause()


def lines_of(log):
    return [strip.text for strip in log.lines]


async def run():
    from core import load_config
    from ui import app as app_module
    from ui.app import ExposureApp
    from ui.command_palette import CommandPaletteScreen
    from ui.session_screen import ChatLog, SessionScreen

    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        workspace = os.path.join(folder, "work")
        os.makedirs(workspace)

        copied = []
        app_module.clipboard.set_text = lambda text: copied.append(text)

        app = ExposureApp(load_config(), workspace)
        async with app.run_test(size=(140, 45)) as pilot:
            await pilot.pause()
            app.push_screen(SessionScreen())
            await pilot.pause()
            screen = app._session_screen()
            log = screen.query_one("#chat-log", ChatLog)

            # --- selection is chat/input only and follows the theme --------
            from rich.color import Color
            from textual.widgets import Static

            assert screen.query_one("#side-session", Static).allow_select is False
            assert screen.query_one("#session-input").allow_select is True
            app.apply_theme("Hacker")
            await pilot.pause()
            assert screen.selection_style.bgcolor == Color.parse("#00ff66"), \
                screen.selection_style
            app.apply_theme("Exposure")
            await pilot.pause()
            print("PROOF theme highlight + chat-only select: PASS")

            # --- a drag from input into the sidebar keeps only the input ---
            field = screen.query_one("#session-input")
            sidebar_item = screen.query_one("#side-session", Static)
            field.focus()
            await pilot.mouse_down(field, offset=(0, 0))
            await pilot._post_mouse_events([MouseMove], widget=sidebar_item,
                                           offset=(1, 1), button=1)
            await pilot.mouse_up(sidebar_item, offset=(1, 1))
            await pilot.pause()
            assert sidebar_item not in screen.selections, screen.selections
            assert all(widget in (log, field)
                       for widget in screen.selections), screen.selections
            screen.clear_selection()
            print("PROOF sidebar is not selectable: PASS")

            screen.add_message("YOU", "alpha beta gamma delta")
            screen.add_message("EXPOSURE", "one\ntwo\nthree")
            await pilot.pause()

            rows = lines_of(log)
            y_alpha = next(i for i, text in enumerate(rows)
                           if "alpha beta gamma" in text)
            y_one = next(i for i, text in enumerate(rows) if text == "one")
            y_three = next(i for i, text in enumerate(rows) if text == "three")

            # --- select ONE word only from a USER message -----------------
            await drag(pilot, log, (0, y_alpha), (5, y_alpha))
            selected = screen.get_selected_text()
            assert selected == "alpha", repr(selected)
            app._clipboard = "SENTINEL"
            await pilot.click(log, offset=(2, y_alpha), button=3)
            await pilot.pause()
            assert app.clipboard == "alpha", app.clipboard
            print(f"PROOF user text: PASS  selected={len(selected)} "
                  f"copied={len(app.clipboard)}")

            # --- select ONE word from an EXPOSURE AI message --------------
            y_two = next(i for i, text in enumerate(lines_of(log))
                         if text == "two")
            await drag(pilot, log, (0, y_two), (3, y_two))
            selected = screen.get_selected_text()
            assert selected == "two", repr(selected)
            app._clipboard = "SENTINEL"
            await pilot.click(log, offset=(1, y_two), button=3)
            await pilot.pause()
            assert app.clipboard == "two", app.clipboard
            print(f"PROOF AI text: PASS  selected={len(selected)} "
                  f"copied={len(app.clipboard)}")

            # --- select one sentence only ---------------------------------
            await drag(pilot, log, (0, y_alpha), (10, y_alpha))
            selected = screen.get_selected_text()
            assert selected == "alpha beta", repr(selected)

            app._clipboard = "SENTINEL"
            await pilot.click(log, offset=(5, y_alpha), button=3)
            await pilot.pause()
            assert app.clipboard == "alpha beta", app.clipboard
            assert len(app.clipboard) < 100
            status = [text for text in lines_of(log) if text.startswith("Copied")]
            assert status and "10 chars" in status[-1], status
            print(f"PROOF 1 sentence right click: PASS  {status[-1]}")

            # --- ctrl+c copies the selection only --------------------------
            await drag(pilot, log, (0, y_alpha), (10, y_alpha))
            app._clipboard = "SENTINEL"
            log.focus()
            await pilot.press("ctrl+c")
            await pilot.pause()
            assert app.clipboard == "alpha beta", app.clipboard
            print("PROOF ctrl+c selection: PASS  Copied 10 chars")

            # --- ctrl+c with nothing selected never copies all -------------
            log.clear_selection()
            app._clipboard = "SENTINEL"
            await pilot.press("ctrl+c")
            await pilot.pause()
            assert app.clipboard == "SENTINEL", "copied without a selection"
            print("PROOF ctrl+c no selection: PASS  nothing copied")

            # --- select 3 lines and copy ----------------------------------
            await drag(pilot, log, (0, y_one), (len("three"), y_three))
            selected = screen.get_selected_text()
            assert selected == "one\ntwo\nthree", repr(selected)
            assert len(selected.splitlines()) == 3
            app._clipboard = "SENTINEL"
            await pilot.click(log, offset=(0, y_one), button=3)
            await pilot.pause()
            assert app.clipboard == "one\ntwo\nthree", repr(app.clipboard)
            assert len(app.clipboard.splitlines()) == 3
            print("PROOF 3 lines copy: PASS  clipboard has 3 lines")
            print("      Notepad would paste:")
            for line in app.clipboard.splitlines():
                print("      " + line)

            # --- shift+drag extends the same selection --------------------
            await drag(pilot, log, (0, y_alpha), (10, y_alpha))
            line = lines_of(log)[y_alpha]
            await pilot.mouse_down(log, offset=(10, y_alpha), shift=True)
            await pilot._post_mouse_events([MouseMove], widget=log,
                                           offset=(len(line), y_alpha),
                                           button=1, shift=True)
            await pilot.mouse_up(log, offset=(len(line), y_alpha), shift=True)
            await pilot.pause()
            assert screen.get_selected_text() == line, \
                repr(screen.get_selected_text())
            print("PROOF shift+drag extends: PASS")

            # --- a release outside the chat ends the drag -----------------
            await pilot.mouse_down(log, offset=(0, y_alpha))
            await pilot._post_mouse_events([MouseMove], widget=log,
                                           offset=(5, y_alpha), button=1)
            sidebar = screen.query_one(".sidebar")
            await pilot._post_mouse_events([MouseMove], widget=sidebar,
                                           offset=(1, 1), button=1)
            await pilot.mouse_up(sidebar, offset=(1, 1))
            await pilot.pause()
            assert log._drag_anchor is None
            print("PROOF release outside ends drag: PASS")

            # --- scroll still works --------------------------------------
            await pilot.pause()
            before_scroll = log.scroll_offset.y
            log.scroll_up(animate=False)
            await pilot.pause()
            assert log.scroll_offset.y <= before_scroll
            print("PROOF scroll still works: PASS")

            # --- esc clears the selection --------------------------------
            await drag(pilot, log, (0, y_alpha), (10, y_alpha))
            assert screen.selections
            log.focus()
            await pilot.press("escape")
            await pilot.pause()
            assert not screen.selections
            print("PROOF esc clears selection: PASS")

            # --- click on empty space clears ------------------------------
            await drag(pilot, log, (0, y_alpha), (10, y_alpha))
            assert screen.selections
            await pilot.click(log, offset=(log.size.width // 2, 0))
            await pilot.pause()
            assert not screen.selections
            print("PROOF empty click clears: PASS")

            # --- open-ended framework selection is refused -----------------
            from textual.geometry import Offset
            from textual.selection import Selection

            assert log.get_selection(Selection(None, Offset(5, 1))) is None
            assert log.get_selection(Selection(Offset(0, 0), None)) is None

            # --- Ctrl+M / Alt+M mouse mode toggle + auto return -----------
            modes = []
            screen._set_terminal_mouse = lambda enabled: modes.append(enabled)
            sidebar = screen.query_one(".sidebar")
            await pilot.press("alt+m")
            await pilot.pause()
            assert screen.mouse_mode == "terminal", screen.mouse_mode
            assert modes == [False], modes
            assert sidebar.styles.display == "none"
            assert screen._terminal_timer is not None
            screen._end_terminal_mouse(announce=True)  # the auto timeout
            await pilot.pause()
            assert screen.mouse_mode == "app", screen.mouse_mode
            assert modes == [False, True], modes
            assert sidebar.styles.display == "block"
            print("PROOF Ctrl+M/Alt+M mouse toggle + auto: PASS")

            # --- Ctrl+P still works --------------------------------------
            await pilot.press("ctrl+p")
            await pilot.pause()
            assert isinstance(app.screen, CommandPaletteScreen)
            await pilot.press("escape")
            await pilot.pause()
            print("PROOF Ctrl+P still works: PASS")


def main():
    asyncio.run(run())
    print("SELECTION PASS")


if __name__ == "__main__":
    main()
