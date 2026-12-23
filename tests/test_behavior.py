"""EXPOSURE.md behavior: parse, defaults, toggles, state labels, Ctrl+P search."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import isolated_memory  # noqa: E402

from core import behavior  # noqa: E402
from tools import set_root  # noqa: E402
from ui.command_palette import palette_items  # noqa: E402


def label_of(items, key):
    return next(label for label, item_key in items if item_key == key)


def search(items, query):
    return [label for label, _key in items if query in label.lower()]


def main():
    # Defaults when there is no file.
    parsed = behavior.parse("")
    assert parsed["guardrail"] is True
    assert parsed["confirm_write"] is True
    assert parsed["auto_fix"] is True
    assert parsed["auto_switch"] is False  # off by default
    assert parsed["personality"] == "normal"
    assert parsed["instructions"] == ""

    # true/false, on/off and yes/no are all accepted; # lines are ignored.
    text = ("guardrail = false\nconfirm_write: off\nauto_fix = NO\n"
            "auto_switch = on\npersonality = teacher\n"
            "# a comment\n## Instructions\nAlways answer in Malay.\n"
            "Keep files small.\n")
    parsed = behavior.parse(text)
    assert parsed["guardrail"] is False
    assert parsed["confirm_write"] is False
    assert parsed["auto_fix"] is False
    assert parsed["auto_switch"] is True
    assert parsed["personality"] == "teacher"
    assert parsed["instructions"] == "Always answer in Malay.\nKeep files small."

    # Ctrl+P labels show the current state exactly.
    items = palette_items(parsed, agent=True)
    assert label_of(items, "guardrail") == "Guardrail: OFF"
    assert label_of(items, "confirm_write") == "Confirm write: OFF"
    assert label_of(items, "auto_fix") == "Auto fix: OFF"
    assert label_of(items, "auto_switch") == "Auto switch: ON"
    assert label_of(items, "agent") == "Agent mode: ON"

    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        set_root(folder)
        behavior._cache = None
        file = behavior.ensure_template()
        assert os.path.isfile(file)
        assert os.path.normcase(os.path.realpath(file)).startswith(
            os.path.normcase(os.path.realpath(folder)))

        # Toggle: the value, the label and the saved file all change.
        assert behavior.toggle("guardrail") is False
        with open(file, encoding="utf-8") as f:
            saved = f.read()
        assert "guardrail = false" in saved
        assert behavior.load()["guardrail"] is False
        assert label_of(palette_items(behavior.load()), "guardrail") == \
            "Guardrail: OFF"
        assert "GUARDRAIL OFF" in behavior.summary()

        # The personality survives a toggle too.
        assert behavior.set_personality("teacher")
        assert behavior.toggle("confirm_write") is False
        assert behavior.load()["personality"] == "teacher"

    # Ctrl+P search finds the behavior commands.
    items = palette_items(behavior.parse(""), agent=False)
    for query in ("behavior", "guardrail", "personality"):
        found = search(items, query)
        print(f"search {query!r} -> {found}")
        assert found, query
    assert "Reload behavior" in search(items, "behavior")
    assert "Guardrail: ON" in search(items, "guardrail")
    assert "Switch personality" in search(items, "personality")

    print("BEHAVIOR PASS")


if __name__ == "__main__":
    main()
