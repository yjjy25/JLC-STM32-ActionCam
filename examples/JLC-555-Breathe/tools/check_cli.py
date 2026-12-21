"""Check the installed editor and its CLI without touching any project."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys


def run(executable, *args):
    r = subprocess.run([executable, *args], capture_output=True, check=True,
                       encoding="utf-8", errors="replace", timeout=30)
    return r.stdout.lstrip("\ufeff\r\n ")


def value(executable, *args):
    obj = json.loads(run(executable, *args))
    if not obj.get("ok"):
        raise RuntimeError(obj.get("error", "CLI call failed"))
    return obj["value"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", default=os.environ.get("LCEDA_CLI") or shutil.which("lceda-pro"))
    args = parser.parse_args()
    if not args.exe:
        parser.error("Set LCEDA_CLI or pass --exe with the desktop client path.")
    header = run(args.exe, "--help").splitlines()[0]
    version = re.search(r"\b(\d+)\.(\d+)\.(\d+)", header)
    if not version or tuple(map(int, version.groups())) < (4, 1, 118):
        raise RuntimeError("This workflow requires EDA Pro 4.1.118 or later.")
    print(header)
    check = value(args.exe, "doctor")
    print("connected =", check.get("connected"), "versionMatch =", check.get("versionMatch"))
    if not (check.get("connected") and check.get("versionMatch")):
        raise RuntimeError("Open the matching desktop editor first, then retry.")
    print("mode =", value(args.exe, "mode", "query")["mode"])


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
