"""Create a local, non-secret evidence manifest for the open-source review."""

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(command):
    process = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return process.returncode, process.stdout, process.stderr


def git_history():
    code, output, error = run(
        ["git", "log", "-n", "30", "--date=iso-strict", "--format=%H%x09%ad%x09%s"]
    )
    if code:
        raise RuntimeError(error.strip() or "git log failed")
    rows = []
    for line in output.splitlines():
        commit, date, subject = line.split("\t", 2)
        rows.append({"commit": commit, "date": date, "subject": subject})
    return rows


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def model_evidence(folder):
    summary_path = folder / "summary.json"
    if not summary_path.is_file():
        raise ValueError(f"missing {summary_path}")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    runs = summary.get("runs", [])
    if len(runs) < 3 or any(run.get("state") != "PASS" for run in runs):
        raise ValueError("need at least three PASS model runs")
    evidence = []
    for run in runs:
        output = folder / run["output"]
        report = json.loads((output / "verification.json").read_text(encoding="utf-8"))
        if report.get("state") != "PASS":
            raise ValueError(f"model report failed: {run['model']}")
        evidence.append(
            {
                "model": run["model"],
                "api": run.get("api"),
                "state": report["state"],
                "usage": run.get("usage", {}),
                "plan_sha256": report.get("normalized_plan_sha256"),
                "verification": str((output / "verification.json").relative_to(ROOT)),
                "io_csv_sha256": sha256(output / "io.csv"),
            }
        )
    return evidence


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models-dir", type=Path, help="verified/ directory from dsh_reproduce.py")
    parser.add_argument("--out", type=Path, default=Path("build/review/review-manifest.json"))
    args = parser.parse_args(argv)
    code, output, error = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"])
    if code:
        raise SystemExit("unit tests failed\n" + (error or output))
    history = git_history()
    if len(history) < 3:
        raise SystemExit(
            "GitHub submission needs at least three real commits in the current history"
        )
    manifest = {
        "generated_at": datetime.now(UTC).isoformat(),
        "repository": str(ROOT),
        "head": history[0]["commit"],
        "history_count_checked": len(history),
        "history": history,
        "tests": {"command": "python -m unittest discover -s tests -v", "state": "PASS"},
        "models": model_evidence(args.models_dir.resolve()) if args.models_dir else [],
        "privacy": {
            "raw_responses_saved": False,
            "api_keys_saved": False,
            "reasoning_saved": False,
        },
    }
    destination = args.out.resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "state": "PASS",
                "manifest": str(destination),
                "models": len(manifest["models"]),
                "commits_checked": len(history),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
