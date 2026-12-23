"""Phase 5: always-on spinner with task text and elapsed seconds."""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import isolated_memory  # noqa: E402


async def run():
    from textual.widgets import Static

    from core import load_config
    from ui.app import ExposureApp
    from ui.session_screen import SessionScreen

    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        app = ExposureApp(load_config(), folder)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            app.push_screen(SessionScreen())
            await pilot.pause()
            screen = app._session_screen()
            assert screen is not None

            screen.start_thinking("THINKING...")
            await pilot.pause(0.3)
            line = str(screen.query_one("#thinking", Static).content)
            assert "THINKING" in line and line.rstrip().endswith("s"), line

            app._show_task("read hello.py")
            await pilot.pause(0.2)
            line = str(screen.query_one("#thinking", Static).content)
            assert "READING hello.py" in line, line

            app._show_task("run python hello.py")
            await pilot.pause(0.2)
            line = str(screen.query_one("#thinking", Static).content)
            assert "RUNNING command" in line, line

            # A provider round must not stop the animation.
            with app._thinking("thinking..."):
                pass
            await pilot.pause(0.2)
            assert screen.thinking is True
            line = str(screen.query_one("#thinking", Static).content)
            assert "THINKING" in line, line

            screen.stop_thinking()
            await pilot.pause(0.2)
            assert str(screen.query_one("#thinking", Static).content) == ""


def main():
    asyncio.run(run())
    print("PHASE 5 PASS")


if __name__ == "__main__":
    main()
