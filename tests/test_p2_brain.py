"""P2 BRAIN: project memory, token saver, image path, vision switch back."""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import isolated_memory  # noqa: E402


async def app_test(folder, image):
    from core import load_config, model_select
    from ui.app import ExposureApp
    from ui.session_screen import SessionScreen

    app = ExposureApp(load_config(), folder)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause()
        app.push_screen(SessionScreen())
        await pilot.pause()
        old = (app.state["config"].get("provider"),
               app.state["config"].get("model"))
        app._prepare_model("look at this", [image])
        assert app.state["config"]["provider"] == "OPENROUTER"
        assert app.state["config"]["model"] == model_select.VISION_MODEL
        assert app._vision_restore is not None
        app._finish_message()
        assert app._vision_restore is None
        assert app.state["config"].get("provider") == old[0]
        assert app.state["config"].get("model") == old[1]


def main():
    from core import project_memory, prompt, token_saver
    from ui.session_screen import image_path

    assert project_memory.add("Uses Textual for the UI") == \
        "Uses Textual for the UI"
    assert "Uses Textual" in project_memory.summary()
    text = prompt.build_system_prompt("root", ["a.py"],
                                     project_memory=project_memory.summary())
    assert "Project memory" in text and "Uses Textual" in text
    project_memory.clear()
    assert project_memory.load() == []

    messages = ([{"role": "system", "content": "S" * 100}]
                + [{"role": "user", "content": "word " * 100}
                   for _ in range(8)])
    fitted = token_saver.fit(messages, max_tokens=800, keep_last=2)
    assert token_saver.total_tokens(fitted) <= 800, token_saver.total_tokens(fitted)
    assert fitted[0] is messages[0]
    assert fitted[-1] is messages[-1]
    assert len(fitted) < len(messages)

    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        workspace = os.path.join(folder, "work")
        os.makedirs(workspace)
        image = os.path.join(folder, "shot.png")
        with open(image, "wb") as f:
            f.write(b"fake png")
        assert image_path(image) == image
        assert image_path("not-a-file.png") is None
        assert image_path("hello.txt") is None
        asyncio.run(app_test(workspace, image))

    print("P2 BRAIN PASS")


if __name__ == "__main__":
    main()
