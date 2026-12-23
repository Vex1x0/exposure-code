"""Phase 2: session auto name and manual rename override."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import isolated_memory  # noqa: E402

from core import memory  # noqa: E402


def main():
    topic = memory.make_topic("Please can you help me build a login page with python?")
    assert len(topic) <= 24, topic
    assert topic.startswith("Build"), topic

    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        memory.new_session("New chat")
        name = memory.auto_name_session("fix the broken python import error")
        assert name == "Fix the broken python", name
        assert memory.session_name() == name

        manual = memory.rename_session("My own name")
        assert manual == "My own name"
        assert memory.auto_name_session("another topic here") is None
        assert memory.session_name() == "My own name"

        saved = memory.list_sessions()[-1]
        assert saved["name"] == "My own name", saved
        assert saved.get("named_by_user") is True, saved

        memory.new_session("New chat")
        first = memory.auto_name_session("explain closures in javascript")
        assert first == "Explain closures in", first
        memory.add_turn(memory.load_history(), "hello", "hi", 30)
        assert memory.auto_name_session("second message") is None
        assert memory.session_name() == first

    print("PHASE 2 PASS")


if __name__ == "__main__":
    main()
