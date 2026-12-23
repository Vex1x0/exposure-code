"""All phases together in one headless app, checking nothing else broke."""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import isolated_memory  # noqa: E402

from core import memory  # noqa: E402


async def wait_for(pilot, condition, tries=120):
    for _ in range(tries):
        await pilot.pause(0.1)
        if condition():
            return True
    return False


def text_of(widget):
    return str(getattr(widget, "content", ""))


async def run():
    from textual.widgets import Static

    from core import behavior, load_config
    from providers import catalog
    from tools import get_root
    from ui import app as app_module
    from ui.app import THEMES, ExposureApp
    from ui.session_screen import SessionScreen

    assert "MISTRAL" not in [name for name, _ in catalog(load_config())]
    assert len(THEMES) == 15, len(THEMES)
    assert len({theme["css"] for theme in THEMES}) == 15

    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        workspace = os.path.join(folder, "work")
        os.makedirs(workspace)

        config = load_config()
        app = ExposureApp(config, workspace)
        saved = []
        app_module.save_config = lambda cfg: saved.append(dict(cfg))
        app.save_config = app_module.save_config

        async with app.run_test(size=(140, 45)) as pilot:
            await pilot.pause()
            app.push_screen(SessionScreen())
            await pilot.pause()
            screen = app._session_screen()
            session_file = memory.active_session()["file"]
            assert "%" in text_of(screen.query_one("#side-tokens", Static))
            assert "TOTAL" in str(screen.usage_text())

            # --- EXPOSURE.md exists and the toggles write it back ----------
            behavior_file = os.path.join(workspace, "EXPOSURE.md")
            assert os.path.isfile(behavior_file), behavior_file
            assert text_of(screen.query_one("#side-guardrail", Static)) == "ON"
            assert text_of(screen.query_one("#side-personality", Static)) == "NORMAL"
            assert text_of(screen.query_one("#side-auto-switch", Static)) == "OFF"
            assert text_of(screen.query_one(".side-value", Static)) is not None
            # auto switch is off by default, so the model counts as locked
            locked = text_of(screen.query_one("#side-model-locked", Static))
            assert locked.startswith("ON"), locked
            app.toggle_behavior("guardrail")
            await pilot.pause()
            assert behavior.load()["guardrail"] is False
            assert text_of(screen.query_one("#side-guardrail", Static)) == "OFF"
            with open(behavior_file, encoding="utf-8") as f:
                assert "guardrail = false" in f.read()
            app.toggle_behavior("guardrail")
            await pilot.pause()
            assert behavior.load()["guardrail"] is True

            # --- personality switch, no restart ----------------------------
            app._personality_result("teacher")
            await pilot.pause()
            assert behavior.personality_name() == "teacher"
            assert text_of(screen.query_one("#side-personality", Static)) == "TEACHER"
            labels = [label for label, _key in app.palette_items()]
            assert "Guardrail: ON" in labels
            assert "Agent mode: OFF" in labels
            app._personality_result("normal")
            await pilot.pause()

            # --- chat auto rename (first chat) -----------------------------
            app_module.brain.reply = lambda text, state, mode="normal", agent=False, on_delta=None: \
                memory.add_turn(state["history"], text, "ok", 30)
            app.send_message("please explain decorators in python")
            assert await wait_for(pilot, lambda: not app.busy)
            expected = memory.make_topic("please explain decorators in python")
            assert memory.session_name() == expected, memory.session_name()
            assert len(expected) <= 24
            tab = screen.tab_widgets.get(session_file)
            assert tab is not None and tab.full_name == expected
            sidebar = text_of(screen.query_one("#side-session", Static))
            assert sidebar == expected, sidebar

            # --- manual rename wins and updates the tab --------------------
            app._route_slash("/rename My manual session")
            await pilot.pause()
            assert memory.session_name() == "My manual session"
            assert screen.tab_widgets[session_file].full_name == "My manual session"

            # --- auto model pick also updates MODEL right away --------------
            from core import model_select
            app.manual_model = None
            behavior.write({"auto_switch": True})
            app.state["config"]["provider"] = "AUTO"
            app._prepare_model("write a python function")
            await pilot.pause()
            expected_model = model_select.choose(
                "write a python function", app.mode, False, None)[0]
            assert text_of(screen.query_one("#side-model", Static)) == \
                expected_model
            assert text_of(screen.query_one("#side-brain", Static)) == "AUTO"
            behavior.write({"auto_switch": False})

            # --- model switch: sidebar BRAIN/MODEL right away ---------------
            app.select_provider_model("OPENROUTER",
                                      "nvidia/nemotron-3.5-super-vl:free")
            await pilot.pause()
            assert text_of(screen.query_one("#side-model", Static)) == \
                "nvidia/nemotron-3.5-super-vl:free"
            assert text_of(screen.query_one("#side-brain", Static)) == "OPENROUTER"
            assert app.auto_line.startswith("MANUAL")

            # --- model menu: simple list, current mark only -----------------
            app.show_model_menu()
            await pilot.pause()
            labels = [label for label, _ in app.screen.items]
            assert not any("VISION" in x for x in labels)
            assert sum(1 for x in labels if x.startswith("* ")) == 1, labels[:3]
            await pilot.press("escape")
            await pilot.pause()

            # --- all 15 themes still apply (only when the user picks) -------
            saves_before_themes = len(saved)
            for theme in THEMES:
                app.apply_theme(theme["name"])
                assert app.theme_name == theme["name"]
            assert app.theme_name == THEMES[-1]["name"]
            app.apply_theme(config.get("theme", "Exposure"))
            assert len(saved) == saves_before_themes, \
                "theme change must not save unless asked"

            # --- workspace switch does not move config/memory ----------------
            new_ws = app.change_workspace("sub")
            await pilot.pause()
            assert new_ws and os.path.isdir(new_ws)
            assert os.path.realpath(get_root()) == os.path.realpath(new_ws)
            footer = text_of(screen.query_one(".footer-left", Static))
            assert footer == new_ws
            app.change_workspace(workspace)
            await pilot.pause()

            # --- animation: searching / editing -----------------------------
            app._show_task("search def main")
            await pilot.pause(0.2)
            line = text_of(screen.query_one("#thinking", Static))
            assert "SEARCHING files" in line, line
            app._show_task("edit hello.py")
            await pilot.pause(0.2)
            line = text_of(screen.query_one("#thinking", Static))
            assert "EDITING hello.py" in line, line

            # --- streaming text goes into the thinking line ----------------
            app._append_delta("partial answer")
            await pilot.pause()
            assert "partial answer" in text_of(screen.query_one("#thinking", Static))
            app._append_assistant("partial answer")
            await pilot.pause()
            assert text_of(screen.query_one("#thinking", Static)) == ""
            screen.stop_thinking()

            # --- the editor and the python runner are gone ------------------
            assert not hasattr(screen, "open_file")
            assert not hasattr(screen, "action_run_python")
            keys = [binding.key for binding in screen.BINDINGS]
            assert "ctrl+e" not in keys and "ctrl+r" not in keys, keys


def main():
    asyncio.run(run())
    print("INTEGRATION PASS")


if __name__ == "__main__":
    main()
