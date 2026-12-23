"""Memory lock: the usage listener must run after the lock is released.

If note_usage kept the lock while the listener switched to the UI thread,
the UI thread would wait for the same lock and the app would freeze.
"""
import os
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import isolated_memory  # noqa: E402

from core import memory  # noqa: E402


def main():
    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        result = {}

        def listener():
            # Another thread (like the UI thread) must be able to take the lock.
            def other():
                got = memory._LOCK.acquire(timeout=1.0)
                result["free"] = got
                if got:
                    memory._LOCK.release()
            thread = threading.Thread(target=other)
            thread.start()
            thread.join(3)

        memory.set_usage_listener(listener)
        memory.note_usage("GROQ")
        memory.set_usage_listener(None)
        assert result.get("free") is True, \
            "note_usage held the lock while the listener ran (deadlock)"
        assert memory.load_usage()["providers"]["GROQ"]["used"] == 1

    print("LOCK PASS")


if __name__ == "__main__":
    main()
