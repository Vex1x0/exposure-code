"""P5 SESSIONS: export/import with redaction, config get/set/reset."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import isolated_memory  # noqa: E402


def main():
    from commands import config_cmd
    from core import load_config, memory, router, session_export

    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        workspace = os.path.join(folder, "work")
        os.makedirs(workspace)

        saved = []
        config_cmd.save_config = lambda cfg: saved.append(dict(cfg))

        secret = "sk-" + "B" * 30
        session = memory.new_session("Test Chat", workspace=workspace)
        history = []
        memory.add_turn(history, "my key is " + secret,
                        "I can help with that.", 30)
        memory._session = list(history)
        memory._save_active()
        session = memory.list_sessions()[0]
        assert len(session["messages"]) == 2

        # Redaction never echoes the secret value
        assert secret not in session_export.to_markdown(session)
        assert secret not in session_export.to_json(session)
        assert "[REDACTED]" in session_export.to_markdown(session)

        md_path = session_export.export_session(1, os.path.join(folder, "chat.md"))
        json_path = session_export.export_session(1, os.path.join(folder, "chat.json"),
                                                  "json")
        default_path = session_export.export_session()
        for path in (md_path, json_path, default_path):
            assert os.path.isfile(path)
            assert secret not in open(path, encoding="utf-8").read()

        imported_json = session_export.import_session(json_path)
        assert imported_json["name"].startswith("Imported: Test Chat")
        assert len(imported_json["messages"]) == 2
        assert secret not in str(imported_json)
        imported_md = session_export.import_session(md_path)
        assert len(imported_md["messages"]) == 2

        bad = os.path.join(folder, "bad.json")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("{not json")
        for path in (bad, os.path.join(folder, "missing.md")):
            try:
                session_export.import_session(path)
                raise AssertionError("bad import did not fail cleanly")
            except session_export.ToolError:
                pass

        state = {"config": load_config()}
        router.route("/export 1 md " + os.path.join(folder, "router.md"), state)
        assert os.path.isfile(os.path.join(folder, "router.md"))
        router.route("/import " + os.path.join(folder, "router.md"), state)
        router.route("/config", state)
        router.route("/config get timeout", state)
        router.route("/config set timeout 45", state)
        assert state["config"]["timeout"] == 45 and saved
        router.route("/config set stream false", state)
        assert state["config"]["stream"] is False
        router.route("/config set max_rounds nope", state)
        assert state["config"]["max_rounds"] == 6
        router.route("/config set bogus 1", state)
        router.route("/config reset", state)
        assert state["config"]["timeout"] == 60
        assert state["config"]["stream"] is True

    print("P5 SESSIONS PASS")


if __name__ == "__main__":
    main()
