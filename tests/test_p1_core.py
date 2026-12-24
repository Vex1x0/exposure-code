"""P1 CORE: index, secrets, permissions, sandbox, git, tests, multi diff, undo."""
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
    from core import backups, brain, index, permissions, secrets
    from tools import git_tool, sandbox, set_root, test_runner
    from tools.create_file import create_file
    from tools.edit_file import edit_file
    from tools import ToolError

    permissions._mode = None

    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        workspace = os.path.join(folder, "work")
        os.makedirs(workspace)
        set_root(workspace)
        index.INDEX_FILE = os.path.join(folder, "code_index.json")
        permissions.FILE = os.path.join(folder, "permissions.json")
        permissions._mode = None

        # ---- codebase index ------------------------------------------
        write(workspace, "a.py", "import os\n\ndef hello():\n    pass\n\nclass Thing:\n    pass\n")
        write(workspace, "b.md", "# notes\n")
        data = index.build()
        assert len(data["files"]) == 2, data["files"].keys()
        hits = index.search("hello")
        assert any(rel == "a.py" and "def hello" in what for rel, what in hits), hits
        assert "2 files" in index.stats(), index.stats()

        # ---- secret scanner (value must never be printed) ------------
        fake = "sk-" + "A" * 30
        write(workspace, "leak.py", f'API_KEY = "{fake}"\n')
        write(workspace, "safe.py", 'API_KEY = os.getenv("OPENROUTER_API_KEY")\n')
        findings = secrets.scan(workspace)
        assert any(rel == "leak.py" and line == 1 for rel, line, _ in findings), findings
        assert not any(rel == "safe.py" for rel, _, _ in findings), findings
        shown = "\n".join(secrets.format_findings(findings))
        assert fake not in shown, "the scanner printed the value!"
        os.remove(os.path.join(workspace, "leak.py"))

        # ---- permissions --------------------------------------------
        assert permissions.set_mode("read") == "read"
        assert permissions.can_write() is False
        try:
            create_file("blocked.txt", "no")
            raise AssertionError("read mode allowed a write")
        except ToolError:
            pass
        assert permissions.set_mode("full") == "full"
        assert permissions.needs_confirm() is False
        create_file("allowed.txt", "yes")
        assert os.path.isfile(os.path.join(workspace, "allowed.txt"))
        assert permissions.set_mode("ask") == "ask"
        assert permissions.needs_confirm() is True

        # ---- sandbox removes API keys from the child env -------------
        os.environ["OPENROUTER_API_KEY"] = "do-not-leak"
        try:
            env = sandbox.clean_env()
            assert "OPENROUTER_API_KEY" not in env
            assert "PATH" in env
            code, output, _cut = sandbox.run(
                'python -c "import os; print(os.environ.get(\'OPENROUTER_API_KEY\', \'MISSING\'))"',
                workspace)
            assert code == 0 and "MISSING" in output, output
            assert "do-not-leak" not in output
        finally:
            os.environ.pop("OPENROUTER_API_KEY", None)

        # ---- git inside the workspace -------------------------------
        write(workspace, "g.txt", "one\n")
        git_tool.run("init")
        git_tool.run("config", "user.name", "Test")
        git_tool.run("config", "user.email", "test@example.com")
        assert "g.txt" in git_tool.status()
        git_tool.add(".")
        git_tool.commit("first commit")
        assert "first commit" in git_tool.log()

        # ---- test runner -------------------------------------------
        write(workspace, "test_sample.py",
              "import unittest\n\nclass T(unittest.TestCase):\n"
              "    def test_ok(self):\n        self.assertEqual(1, 1)\n")
        assert test_runner.has_tests(workspace)
        code, output = test_runner.run()
        assert code == 0, output
        assert "1 passed" in output or "OK" in output, output

        # ---- multi-file diff: one approval for two edits ------------
        write(workspace, "m1.txt", "old one\n")
        write(workspace, "m2.txt", "old two\n")
        answers = []
        brain.terminal.show_diff = lambda old, new, name: None
        brain.terminal.ask_yes_no = lambda question: answers.append(question) or True
        brain.run_actions([("EDIT", "m1.txt", "new one"), ("EDIT", "m2.txt", "new two")], [])
        assert len(answers) == 1, answers
        assert open(os.path.join(workspace, "m1.txt"), encoding="utf-8").read().strip() == "new one"
        assert open(os.path.join(workspace, "m2.txt"), encoding="utf-8").read().strip() == "new two"

        write(workspace, "m3.txt", "keep three\n")
        write(workspace, "m4.txt", "keep four\n")
        brain.terminal.ask_yes_no = lambda question: False
        brain.run_actions([("EDIT", "m3.txt", "changed"), ("EDIT", "m4.txt", "changed")], [])
        assert open(os.path.join(workspace, "m3.txt"), encoding="utf-8").read().strip() == "keep three"
        assert open(os.path.join(workspace, "m4.txt"), encoding="utf-8").read().strip() == "keep four"

        # ---- rollback several edits --------------------------------
        edit_file("m3.txt", "rollback one")
        edit_file("m4.txt", "rollback two")
        restored = backups.undo_many(workspace, 2)
        assert len(restored) == 2, restored
        assert open(os.path.join(workspace, "m3.txt"), encoding="utf-8").read().strip() == "keep three"
        assert open(os.path.join(workspace, "m4.txt"), encoding="utf-8").read().strip() == "keep four"

    print("P1 CORE PASS")


if __name__ == "__main__":
    main()
