"""Phase 4: refined UI and the simple model menu (current mark only)."""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import isolated_memory  # noqa: E402


async def menu_test():
    from core import load_config
    from ui.app import ExposureApp
    from ui.command_palette import ListMenuScreen
    from ui.session_screen import SessionScreen

    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        config = load_config()
        app = ExposureApp(config, folder)
        picked = []
        app.select_model = lambda value: picked.append(value)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            app.push_screen(SessionScreen())
            await pilot.pause()
            app.show_model_menu()
            await pilot.pause()
            menu = app.screen
            assert isinstance(menu, ListMenuScreen), menu
            assert menu.TITLE == "SWITCH MODEL"
            labels = [label for label, _ in menu.items]
            assert labels, labels
            assert not any("VISION" in label for label in labels), labels[:3]
            assert all("|" in label for label in labels), labels[:3]
            assert sum(1 for label in labels if label.startswith("* ")) == 1, \
                labels[:3]
            before = menu.index
            await pilot.press("down")
            await pilot.pause()
            assert menu.index == before + 1
            await pilot.press("enter")
            await pilot.pause()
            assert picked, "Enter did not switch the model"


def main():
    asyncio.run(menu_test())
    print("PHASE 4 PASS")


if __name__ == "__main__":
    main()
