"""The 3 UI fixes: reading animation, select/copy/paste, long + image paste."""
import asyncio
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import isolated_memory  # noqa: E402


async def wait_for(pilot, condition, tries=80):
    for _ in range(tries):
        await pilot.pause(0.1)
        if condition():
            return True
    return False


def text_of(widget):
    return str(getattr(widget, "content", ""))


async def run():
    from textual.widgets import Input, RichLog, Static
    from core import load_config, model_select
    from ui import app as app_module
    from ui.app import ExposureApp
    from ui.command_palette import CommandPaletteScreen
    from ui.session_screen import SessionScreen, SlashInput

    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        workspace = os.path.join(folder, "work")
        os.makedirs(workspace)
        with open(os.path.join(workspace, "hello.py"), "w",
                  encoding="utf-8") as f:
            f.write("print('hello')\n")

        copied = []
        app_module.clipboard.set_text = lambda text: copied.append(text)

        app = ExposureApp(load_config(), workspace)
        async with app.run_test(size=(140, 45)) as pilot:
            await pilot.pause()
            app.push_screen(SessionScreen())
            await pilot.pause()
            screen = app._session_screen()
            field = screen.query_one("#session-input", SlashInput)

            # 1. reading animation is immediate and never blank
            app.busy = True
            from core import brain
            brain.do_action("READ", "hello.py", "")
            line = text_of(screen.query_one("#thinking", Static))
            assert "READING hello.py" in line, line
            await pilot.pause(0.3)
            line = text_of(screen.query_one("#thinking", Static))
            assert "READING hello.py" in line, line
            assert re.search(r"\d+s", line), line
            assert screen._spinner_timer is not None

            screen.show_stream("partial answer")
            assert "partial answer" in text_of(screen.query_one("#thinking",
                                                               Static))
            assert screen.thinking is True
            app._show_task("search def main")
            await pilot.pause(0.2)
            line = text_of(screen.query_one("#thinking", Static))
            assert "SEARCHING files" in line, line
            app.busy = False
            screen.stop_thinking()
            assert text_of(screen.query_one("#thinking", Static)) == ""
            print("PROOF reading animation: PASS")

            # 2. select + copy from input and from chat
            field.value = "hello world"
            field.selection = (0, 5)
            await pilot.press("ctrl+c")
            await pilot.pause()
            assert app.clipboard == "hello", app.clipboard
            assert copied and copied[-1] == "hello", copied

            from textual.geometry import Offset
            from textual.selection import Selection

            screen.add_message("YOU", "chat copy test")
            await pilot.pause()
            log = screen.query_one("#chat-log", RichLog)
            rows = [strip.text for strip in log.lines]
            row = next(i for i, text in enumerate(rows)
                       if "chat copy test" in text)
            screen.selections = {
                log: Selection.from_offsets(Offset(0, row),
                                            Offset(len("chat copy"), row))
            }
            selected = screen.get_selected_text()
            assert selected == "chat copy", selected
            screen.action_copy_text()
            await pilot.pause()
            assert app.clipboard == selected
            print("PROOF select + copy: PASS")

            # Ctrl+P still opens the command palette
            await pilot.press("ctrl+p")
            await pilot.pause()
            assert isinstance(app.screen, CommandPaletteScreen), app.screen
            await pilot.press("escape")
            await pilot.pause()

            # 3a. long paste is collapsed, expands, and is sent in full
            original = "\n".join(f"line {number}" for number in range(1, 17))
            field.value = ""
            field.insert_paste(original)
            assert field.value == "[Pasted 16 lines]", field.value
            text, images = field.consume(field.value)
            assert text == original and images == [], (text[:30], images)

            field.value = ""
            field.insert_paste(original)
            assert field.expand_last_paste()
            assert "line 16" in field.value

            field.value = ""
            field.insert_paste(original)
            assert field.remove_last_paste()
            assert field.value == ""

            field.value = ""
            field.insert_paste("a\nb")
            assert field.value == "a b", field.value
            print("PROOF long paste: PASS  [Pasted 16 lines]")

            # 3b. image paste marker + vision message
            image = os.path.join(folder, "pasted.png")
            with open(image, "wb") as f:
                f.write(b"fake png bytes")
            app_module.clipboard.read_clipboard = lambda: ("image", image)
            field.value = ""
            screen.paste_clipboard(field)
            assert await wait_for(pilot, lambda: "[Image pasted]" in field.value)
            text, images = field.consume(field.value)
            assert images == [image], images
            assert text == "", text

            assert model_select.supports_vision(model_select.VISION_MODEL)
            assert not model_select.supports_vision("z-ai/glm-5.3:free")
            message = brain.user_message("look", [image])
            assert isinstance(message["content"], list)
            assert message["content"][1]["image_url"]["url"].startswith(
                "data:image/png;base64,")
            print("PROOF image paste: PASS  [Image pasted]")

            # 3c. a text-only manual model switches to vision, then back
            app.manual_model = "z-ai/glm-5.3:free"
            app.state["config"]["model"] = "z-ai/glm-5.3:free"
            old_provider = app.state["config"].get("provider")
            old_model = app.state["config"].get("model")
            called = []
            app_module.brain.reply = lambda *a, **k: called.append(k)
            app._process_message("see image", [image])
            await pilot.pause()
            assert called, "the vision message was not sent"
            assert app._vision_restore is None, "vision model was not restored"
            assert app.state["config"].get("model") == old_model, (
                app.state["config"].get("model"), old_model)
            assert app.state["config"].get("provider") == old_provider, (
                app.state["config"].get("provider"), old_provider)
            print("PROOF vision switch back: PASS")


def main():
    asyncio.run(run())
    print("UI FIXES PASS")


if __name__ == "__main__":
    main()
