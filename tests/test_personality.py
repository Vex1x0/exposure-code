"""Personality modes: files, selection, EXPOSURE.md save and prompt injection."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import isolated_memory  # noqa: E402

from core import behavior, personality, prompt  # noqa: E402
from tools import set_root  # noqa: E402


def main():
    names = personality.names()
    for expected in ("teacher", "lazy", "hacker", "yandere", "normal",
                     "student", "roast"):
        assert expected in names, names

    # Every file has the six parts the task asks for.
    for name in names:
        data = personality.get(name)
        assert data and data["text"].strip(), name
        low = data["text"].lower()
        for part in ("name:", "tone:", "language:", "answer length:",
                     "## rules", "## example"):
            assert part in low, (name, part)

    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        set_root(folder)
        behavior._cache = None
        behavior.ensure_template()

        # Default is normal.
        assert personality.current()["key"] == "normal"

        # Switch to teacher: saved in EXPOSURE.md, used by the prompt.
        assert behavior.set_personality("teacher")
        assert behavior.personality_name() == "teacher"
        assert personality.current()["name"] == "Teacher"
        text = prompt.build_system_prompt(
            "root", ["a.py"], personality=personality.current())
        assert "Personality: Teacher" in text
        assert "quiz" in text.lower()

        # A new .md file appears in the list after a reload.
        personality.DIR = os.path.join(folder, "personalities")
        os.makedirs(personality.DIR)
        with open(os.path.join(personality.DIR, "testmode.md"), "w",
                  encoding="utf-8") as f:
            f.write("# Test\n\nname: Test Mode\ntone: testing\n")
        behavior.load(force=True)
        assert "testmode" in personality.names(), personality.names()
        assert personality.get("testmode")["name"] == "Test Mode"
        assert personality.display("testmode") == "Test Mode"

    print("PERSONALITY PASS")


if __name__ == "__main__":
    main()
