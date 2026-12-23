"""Run every phase script in its own process, so pytest and run_all.py agree.

Each phase test is a script with a main() that asserts and exits 0/1. Running
them in separate processes keeps their global state (memory, tools root,
patched modules) isolated.
"""
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = sorted(
    name for name in os.listdir(HERE)
    if name.startswith("test_") and name.endswith(".py")
    and name != "test_all_phases.py"
)


@pytest.mark.parametrize("name", SCRIPTS)
def test_phase_script(name):
    result = subprocess.run(
        [sys.executable, os.path.join(HERE, name)], cwd=HERE)
    assert result.returncode == 0, f"{name} failed (see output above)"
