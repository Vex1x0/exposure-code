"""P6 MCP management + account/paid features default OFF."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import isolated_memory  # noqa: E402
from test_mcp import write_server  # noqa: E402


def main():
    from core import account, mcp, router
    from ui.command_palette import palette_items

    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        config_path = write_server(folder)
        mcp.CONFIG_FILE = config_path
        mcp.reset()

        assert "echo" in mcp.tools_for("fake")
        assert "add" in mcp.tools_for("fake")
        assert "fake: OFF" in "\n".join(
            [mcp.set_enabled("fake", False)] + mcp.status_lines())
        assert mcp.tools_for("fake") == []
        assert "fake: READY" in "\n".join(
            [mcp.set_enabled("fake", True)] + mcp.status_lines())
        assert mcp.stop_one("fake") is True
        for bad in ("unknown", ""):
            try:
                mcp.set_enabled(bad, True)
                raise AssertionError("bad server name accepted")
            except mcp.MCPError:
                pass

        # All account/paid features default OFF and never call a backend
        assert account.summary() == "OFF"
        assert account.enabled_features() == []
        for feature in account.FEATURES:
            assert account.enabled(feature) is False
            assert "OFF" in account.run_feature(feature)
        state = {"config": {}}
        router.route("/account", state)
        router.route("/account feature paid_models", state)
        router.route("/account enable unknown_feature", state)
        router.route("/account enable telemetry", state)
        assert account.enabled("telemetry") is True
        assert account.summary() == "ON (telemetry)"
        assert "no online backend" in account.run_feature("telemetry")
        router.route("/account disable telemetry", state)
        assert account.summary() == "OFF"
        assert "Account: OFF" in [label for label, _ in
                                  palette_items({}, False, "ASK",
                                                account.summary())]
        with open(os.path.join(folder, "account.json"), encoding="utf-8") as f:
            assert json.load(f)["telemetry"] is False

        mcp.stop_all()
        mcp.CONFIG_FILE = os.path.join(os.path.dirname(
            os.path.dirname(os.path.abspath(__file__))), "mcp.json")
        mcp.reset()

    print("P6 MCP + ACCOUNT PASS")


if __name__ == "__main__":
    main()
