"""Run every test_*.py in its own process and print one line per phase."""
import glob
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    files = sorted(glob.glob(os.path.join(HERE, "test_*.py")))
    config_path = os.path.join(os.path.dirname(HERE), "config.json")
    original = None
    if os.path.isfile(config_path):
        with open(config_path, "rb") as f:
            original = f.read()
    failed = []
    for path in files:
        name = os.path.basename(path)
        result = subprocess.run([sys.executable, path], cwd=HERE)
        status = "PASS" if result.returncode == 0 else "FAIL"
        print(f"{status}  {name}")
        if result.returncode != 0:
            failed.append(name)
    if original is not None:  # tests must never leave config.json changed
        with open(config_path, "rb") as f:
            now = f.read()
        if now != original:
            with open(config_path, "wb") as f:
                f.write(original)
            print("config.json was changed by a test and has been restored")
    print()
    if failed:
        print("FAILED: " + ", ".join(failed))
        return 1
    print(f"ALL PASS ({len(files)} test files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
