"""P7 FINAL VERIFY: exposure runs, chat, image, diff, undo, git, editor."""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import isolated_memory  # noqa: E402


class Sink:
    def __init__(self):
        self.lines = []

    def write(self, text):
        self.lines.append(str(text))

    def action(self, text):
        self.lines.append(str(text))

    def show_diff(self, old, new, name):
        self.lines.append(f"DIFF {name}: -{old.strip()} +{new.strip()}")

    def ask_yes_no(self, question):
        return True


async def app_smoke(folder):
    from core import load_config
    from ui.app import ExposureApp
    from ui.home_screen import HomeScreen

    app = ExposureApp(load_config(), folder)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        assert isinstance(app.screen, HomeScreen)
        assert "Alief" in app.help_text().plain
        app.open_chat()
        await pilot.pause()
        assert app._session_screen() is not None
        app.action_commands()
        await pilot.pause()
        await pilot.press("escape")
        await pilot.pause()


def main():
    from core import backups, brain, load_config, memory, permissions, secrets
    from tools import git_tool, set_root
    from ui import terminal
    from tools.create_file import create_file
    from tools.edit_file import edit_file

    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        workspace = os.path.join(folder, "work")
        os.makedirs(workspace)
        set_root(workspace)
        permissions.FILE = os.path.join(folder, "permissions.json")
        permissions._mode = None
        permissions.set_mode("full")

        # 1. exposure runs (Textual app, home screen, chat, Ctrl+P)
        asyncio.run(app_smoke(workspace))

        # 2. chat through the brain with a stub provider
        sink = Sink()
        terminal.set_sink(sink)
        original_ask = brain.provider_ask
        brain.provider_ask = lambda messages, config, on_delta=None: (
            "Hello from Exposure.", "stub-model")
        try:
            state = {"config": load_config(), "history": [],
                     "workspace": workspace}
            brain.reply("hello", state)
        finally:
            brain.provider_ask = original_ask
            terminal.set_sink(None)
        assert any("Hello from Exposure." in line for line in sink.lines), \
            sink.lines
        assert state["history"] and "hello" in str(state["history"][0])

        # 3. image attachment
        image = os.path.join(folder, "pic.png")
        with open(image, "wb") as f:
            f.write(b"fake png")
        message = brain.user_message("look", [image])
        assert message["content"][1]["image_url"]["url"].startswith(
            "data:image/png;base64,")

        # 4. diff display
        diff_sink = Sink()
        terminal.set_sink(diff_sink)
        try:
            terminal.show_diff("old line\n", "new line\n", "a.txt")
        finally:
            terminal.set_sink(None)
        import re
        clean = [re.sub(r"\x1b\[[0-9;]*m", "", line)
                 for line in diff_sink.lines]
        assert any("--- a/a.txt" in line for line in clean), clean
        assert any("-old line" in line for line in clean), clean
        assert any("+new line" in line for line in clean), clean

        # 5. editor + undo / rollback
        terminal.set_sink(Sink())
        try:
            assert "Saved: note.txt" in create_file("note.txt", "first\n")
            assert "Saved: note.txt" in edit_file("note.txt", "second\n")
            assert open(os.path.join(workspace, "note.txt"),
                        encoding="utf-8").read().strip() == "second"
            restored = backups.undo_last(workspace)
            assert restored
            assert open(os.path.join(workspace, "note.txt"),
                        encoding="utf-8").read().strip() == "first"
        finally:
            terminal.set_sink(None)

        # 6. git in the workspace
        git_tool.run("init")
        git_tool.run("config", "user.name", "Verify")
        git_tool.run("config", "user.email", "verify@example.com")
        assert "note.txt" in git_tool.status()
        git_tool.add(".")
        git_tool.commit("verify commit")
        assert "verify commit" in git_tool.log()

        # 7. no secrets anywhere in the project
        findings = secrets.scan(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))
        assert not findings, findings

    print("P7 FINAL VERIFY PASS")


if __name__ == "__main__":
    main()
