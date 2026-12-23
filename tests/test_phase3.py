"""Phase 3: token efficiency helpers."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import isolated_memory  # noqa: E402

from core import brain, memory, prompt  # noqa: E402
from providers import _short_failure  # noqa: E402
from tools import set_root  # noqa: E402


def main():
    assert len(brain.short_result("x" * 10000)) < 10000
    assert "RESULT CUT" in brain.short_result("x" * 10000)
    assert brain.short_result("short") == "short"

    # long provider limit text becomes one short line
    assert _short_failure("GROQ", "429 rate limit") == \
        "GROQ: LIMIT - switch next brain"

    with tempfile.TemporaryDirectory() as folder:
        set_root(folder)
        with open(os.path.join(folder, "big.py"), "w", encoding="utf-8") as f:
            f.write("print('hello')\n" * 2000)
        files = ["big.py"]
        state = {"config": {"max_file_chars": 3000}, "sent_files": set()}
        first = brain.attach_files("look at big.py", files, state)
        assert "Attached file: big.py" in first
        assert len(first) < 3500, len(first)
        second = brain.attach_files("again big.py", files, state)
        assert "Already sent earlier" in second
        assert "print('hello')" not in second

    one = prompt.build_system_prompt("root", ["a.py"], "old notes", "normal", False)
    two = prompt.build_system_prompt("root", ["a.py"], "old notes", "normal", False)
    assert one is two  # cached, not rebuilt
    assert one == two

    history = [{"role": "user", "content": "first question"},
               {"role": "assistant", "content": "first answer"},
               {"role": "user", "content": "second question"},
               {"role": "assistant", "content": "second answer"}]
    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        memory.new_session("summary test")
        kept = memory.compact(list(history), 2)
        assert len(kept) == 2
        summary = memory.load_summary()
        assert "AI answered: first answer" in summary, summary
        assert "user asked: first question" in summary, summary
        # A new session must not see the old session's summary.
        memory.new_session("other session")
        assert memory.load_summary() == ""

    print("PHASE 3 PASS")


if __name__ == "__main__":
    main()
