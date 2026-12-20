"""Optional DSH headless runner. The offline camcheck package needs no PyYAML or credentials."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from camcheck.reproduce import prompt, reproduce


def executable():
    installed = shutil.which("dsh")
    if installed:
        return Path(installed).resolve()
    if os.name == "nt":
        bundled = (
            Path(os.environ["LOCALAPPDATA"])
            / "Programs"
            / "DeepSeek Harness"
            / "resources/runtime/cli/bin/dsh.cmd"
        )
        if bundled.is_file():
            return bundled
    raise FileNotFoundError("DSH not found. Use --dsh to specify the installed CLI.")


def provider_settings(profile, name, models):
    import yaml

    layers = yaml.safe_load(profile.read_text(encoding="utf-8-sig"))
    adapters = [layer for layer in layers if layer.get("id") == "llm-pi-ai"]
    if len(adapters) != 1:
        raise ValueError("expected one llm-pi-ai desktop adapter")
    providers = adapters[0]["config"]["providers"]
    if name not in providers:
        raise ValueError("provider is not configured in the DSH desktop profile")
    source = providers[name]
    # Only a reference to a named credential belongs in the overlay. DSH handles authentication.
    if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]{0,80}", source.get("apiKeyEnv", "")):
        raise ValueError("configure apiKeyEnv in DSH first")
    base = urlsplit(source["baseURL"])
    if not base.hostname or base.username or base.password or base.query or base.fragment:
        raise ValueError("provider requires a base URL without embedded credentials")
    if base.scheme != "https" and not (
        base.scheme == "http" and base.hostname in ("localhost", "127.0.0.1", "::1")
    ):
        raise ValueError("use HTTPS for remote models")
    settings = {field: source[field] for field in ("apiKeyEnv", "api", "baseURL")}
    configured = {model["id"]: model for model in source["models"]}
    if len(set(models)) != len(models) or not set(models) <= configured.keys():
        raise ValueError("select distinct model IDs from the configured DSH provider")
    keys = ("id", "name", "contextWindow", "maxTokens", "input", "reasoning")
    return {
        mid: dict(settings, models=[{k: configured[mid][k] for k in keys if k in configured[mid]}])
        for mid in models
    }


def runner_config(cli, folder, overlay=None):
    import yaml

    argv = [str(cli), "headless"]
    if overlay:
        argv.extend(["--patch", str(overlay)])
    proc = subprocess.run(argv + ["--dump-config"], check=False, cwd=folder, capture_output=True, timeout=30)
    if proc.returncode:
        raise RuntimeError("DSH could not compose its headless profile")
    # Some DSH configs have !!js nodes. BaseLoader treats them strictly as strings.
    layers = yaml.load(proc.stdout.decode("utf-8"), Loader=yaml.BaseLoader)
    return {layer["id"]: layer for layer in layers}


def compose(cli, folder, provider, model, settings):
    cfg = runner_config(cli, folder)
    if not {"agent-default-model", "llm-pi-ai", "credentials"} <= cfg.keys():
        raise ValueError("DSH headless profile is missing the model or credential adapter")
    selected = {"provider": provider, "model": model}
    overlay = [
        {"id": "agent-default-model", "config": selected},
        {"id": "llm-pi-ai", "config": {"providers": {provider: settings}}},
        {"id": "credentials", "disabled": False},
    ]
    # These are pure text tasks. No local tools, project instructions, nested calls or title LLM.
    off = [
        k
        for k in cfg
        if (k.startswith("tool-") and not k.startswith("tool-registry"))
        or k in ("session-title-llm", "agent-instructions", "upstream-skills")
    ]
    overlay.extend({"id": k, "disabled": True} for k in off)
    path = folder / "model.yml"
    path.write_text(json.dumps(overlay, ensure_ascii=False), encoding="utf-8")
    verified = runner_config(cli, folder, path)
    target = verified["agent-default-model"]["config"]
    adapter = verified["llm-pi-ai"]["config"]["providers"][provider]
    if (
        any(target.get(k) != v for k, v in selected.items())
        or any(verified[k].get("disabled") != "true" for k in off)
        or adapter["api"] != settings["api"]
        or model not in {x["id"] for x in adapter["models"]}
    ):
        raise ValueError("DSH configuration check failed")
    return path


def final_event(stream):
    # Never save DSH's event stream: it can include private reasoning and local metadata.
    final = None
    usage = {}
    for line in stream.splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        if event.get("type") == "status" and isinstance(event.get("usage"), dict):
            usage = {
                k: v
                for k, v in event["usage"].items()
                if k in ("inputTokens", "outputTokens", "totalTokens") and type(v) is int
            }
        if event.get("type") == "final":
            if final is not None:
                raise ValueError("multiple final messages")
            if event.get("reason", {}).get("kind") in ("error", "cancelled", "aborted"):
                raise ValueError("DSH task did not complete")
            final = event.get("text")
    if not isinstance(final, str) or not final.strip():
        raise ValueError("DSH returned no final answer")
    return final, usage


def failure(stderr):
    # Report only allowlisted error categories, never headers, keys or raw logs.
    lower = stderr.lower()
    for fragment, code in (
        (b"product is not activated", "PRODUCT_NOT_ACTIVATED"),
        (b"unsupported model", "UNSUPPORTED_MODEL"),
        (b"unauthorized", "AUTH_ERROR"),
        (b"quota", "QUOTA"),
        (b"rate limit", "RATE_LIMIT"),
        (b"timeout", "TIMEOUT"),
    ):
        if fragment in lower:
            return code
    return "DSH_REQUEST_FAILED"


def call(cli, provider, mid, settings, task, out, timeout):
    with TemporaryDirectory(prefix="camcheck-dsh-") as tmp:
        folder = Path(tmp)
        overlay = compose(cli, folder, provider, mid, settings)
        argv = [
            str(cli),
            "headless",
            "--patch",
            str(overlay),
            "--permission-mode",
            "read-only",
            "--approval-policy",
            "never",
            "--json",
            "-",
        ]
        proc = subprocess.run(argv, check=False, cwd=folder, input=task, capture_output=True, timeout=timeout)
    if proc.returncode:
        return {"state": "ERROR", "error": failure(proc.stderr)}
    answer, usage = final_event(proc.stdout)
    result = reproduce(answer, out)
    info = {
        "state": result["state"],
        "usage": usage,
        "reply_bytes": len(answer.encode("utf-8")),
        "reply_sha256": hashlib.sha256(answer.encode("utf-8")).hexdigest(),
    }
    if result["state"] == "PASS":
        info["output"] = out.name
    else:
        info["issues"] = result["issues"]
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", required=True)
    parser.add_argument("--model", action="append", required=True, help="configured ID, repeatable")
    parser.add_argument("--out", type=Path, required=True, help="new folder for verified outputs")
    parser.add_argument("--dsh", type=Path)
    parser.add_argument("--timeout", type=int, default=240, help="per-model timeout in seconds")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    home = Path(os.environ.get("DSH_HOME", Path.home() / ".dsh"))
    cli = args.dsh.resolve() if args.dsh else executable()
    profile = home / "profiles/desktop/cordis.patch.yml"
    targets = provider_settings(profile, args.provider, args.model)
    task = prompt().encode("utf-8")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / "prompt.txt").write_bytes(task)
    summary = {
        "provider": args.provider,
        "prompt_sha256": hashlib.sha256(task).hexdigest(),
        "runs": [],
    }
    for index, (mid, settings) in enumerate(targets.items(), 1):
        print(f"[{index}/{len(targets)}] {mid}", flush=True)
        name = f"{index:02d}-" + re.sub(r"[^a-zA-Z0-9_-]+", "_", mid)[:70]
        start = time.monotonic()
        try:
            result = call(cli, args.provider, mid, settings, task, out / name, args.timeout)
        except subprocess.TimeoutExpired:
            result = {"state": "ERROR", "error": "TIMEOUT"}
        except (
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            RuntimeError,
            OSError,
            RecursionError,
            OverflowError,
        ) as exc:
            result = {"state": "ERROR", "error": type(exc).__name__}
        record = {
            "model": mid,
            "api": settings["api"],
            "seconds": round(time.monotonic() - start, 2),
            **result,
        }
        summary["runs"].append(record)
        (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(record), flush=True)
    return 0 if all(run["state"] == "PASS" for run in summary["runs"]) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ModuleNotFoundError as exc:
        if exc.name != "yaml":
            raise
        sys.exit("The optional DSH runner needs PyYAML. Install with python -m pip install PyYAML.")
    except (OSError, ValueError, KeyError) as exc:
        sys.exit(str(exc))
