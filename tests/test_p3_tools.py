"""P3 TOOLS: structure, lint, format, diff/test/index/structure agent actions."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import isolated_memory  # noqa: E402


def write(folder, name, text):
    path = os.path.join(folder, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def main():
    from core import backups, brain, index, permissions, router
    from tools import code_quality, git_tool, set_root

    permissions._mode = None
    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        workspace = os.path.join(folder, "work")
        os.makedirs(workspace)
        set_root(workspace)
        index.INDEX_FILE = os.path.join(folder, "code_index.json")
        permissions.FILE = os.path.join(folder, "permissions.json")
        permissions._mode = None

        clean = (
            "import os\n\n\nclass Demo:\n    def work(self):\n        return 1\n")
        write(workspace, "clean.py", clean)
        out = code_quality.structure("clean.py")
        assert "import os" in out and "class Demo" in out and "def work()" in out, out
        out = code_quality.structure(".")
        assert "clean.py" in out, out
        assert "no issues" in code_quality.lint("clean.py"), code_quality.lint("clean.py")

        bad = "def broken(:\n    return 1   \n"
        write(workspace, "bad.py", bad)
        report = code_quality.lint("bad.py")
        assert "syntax error" in report and "trailing whitespace" in report, report
        report = code_quality.lint(".")
        assert "bad.py" in report and "2 file(s)" in report, report
        assert "SYNTAX ERROR" in code_quality.structure("bad.py"), \
            code_quality.structure("bad.py")

        # format goes through edit_file: backup + permission + diff
        messy = "def f():  \n    return 1   \n\n\n\n"
        path = write(workspace, "messy.py", messy)
        assert code_quality.check_file("messy.py") is True
        assert permissions.set_mode("full") == "full"
        result = code_quality.format_file("messy.py")
        assert "Saved: messy.py" in result, result
        assert open(path, encoding="utf-8").read() == "def f():\n    return 1\n"
        assert "No formatting changes" in code_quality.format_file("messy.py")
        restored = backups.undo_last(workspace)
        assert restored and open(path, encoding="utf-8").read() == messy

        # parse_actions + do_action for every new safe action
        write(workspace, "test_work.py",
              "import unittest\n\nclass T(unittest.TestCase):\n"
              "    def test_one(self):\n        self.assertEqual(1, 1)\n")
        reply = (
            "[[INDEX: work]]\n"
            "[[STRUCTURE: clean.py]]\n"
            "[[LINT: clean.py]]\n"
            "[[DIFF:]]\n"
            "[[TEST:]]"
        )
        actions = brain.parse_actions(reply)
        assert [a[0] for a in actions] == [
            "INDEX", "STRUCTURE", "LINT", "DIFF", "TEST"], actions
        assert "class Demo" in brain.do_action("STRUCTURE", "clean.py", "")
        assert "no issues" in brain.do_action("LINT", "clean.py", "")
        assert "def work" in brain.do_action("INDEX", "work", "")
        assert "Exit code:" in brain.do_action("TEST", "", "")
        assert isinstance(brain.do_action("DIFF", "", ""), str)

        # /lint, /structure, /format, /diff do not crash through the router
        git_tool.run("init")
        git_tool.run("config", "user.name", "Test")
        git_tool.run("config", "user.email", "test@example.com")
        state = {"config": {}}
        router.route("/lint clean.py", state)
        router.route("/structure clean.py", state)
        router.route("/format messy.py", state)
        router.route("/diff", state)

    print("P3 TOOLS PASS")


if __name__ == "__main__":
    main()
