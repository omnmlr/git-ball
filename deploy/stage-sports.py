"""Rehearse only the repository's sports image recipes with host Python."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
PREFIX = ["FROM python:3.12-slim", "WORKDIR /app"]
SUFFIX = [
    "USER 65534:65534",
    'ENTRYPOINT ["python3", "gitball.py"]',
    'CMD ["--data", "examples/synthetic.json", "--now", '
    '"2025-08-16T18:30:00+01:00", "--whatsapp-fixture", "examples/addressed.json"]',
]
SAMPLES = ["examples/addressed.json", "examples/synthetic.json"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def manifest(root):
    recipe = (root / "deploy/Dockerfile.sports").read_text(encoding="utf-8")
    lines = [line.strip() for line in recipe.splitlines()
             if line.strip() and not line.lstrip().startswith("#")]
    # Intentionally accept only the existing reviewed recipe shape. Never
    # execute shell or custom Dockerfile instructions.
    require(len(lines) == 7 and lines[:2] == PREFIX and lines[-3:] == SUFFIX
            and lines[3] == "COPY examples/ examples/",
            "Sports recipe changed; review its offline staging contract.")
    modules = lines[2].split()
    require(len(modules) >= 3 and modules[0] == "COPY" and modules[-1] == "./",
            "Expected a plain COPY list for sports modules.")
    modules = modules[1:-1]
    require(len(modules) == len(set(modules))
            and all(re.fullmatch(r"[a-z][a-z0-9_]*\.py", name) for name in modules)
            and {"gitball.py", "gitball_gateway.py"}.issubset(modules),
            "Expected unique root-level Python modules including both sports entry points.")
    return modules + SAMPLES, json.loads(lines[-1][4:])


def stage(root, work):
    files, args = manifest(root)
    for name in files:
        source = root / name
        require(source.is_file() and source.resolve() == source,
                "Staging input is missing or linked: " + name)
        target = work / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)

    env = {"PATH": os.defpath, "HOME": str(work), "TZ": "UTC", "LC_ALL": "C"}

    def run(*args, stdin=""):
        result = subprocess.run(
            [sys.executable, "-E", "-S", "-B", "-X", "utf8", *args], cwd=work,
            env=env, input=stdin, text=True, encoding="utf-8", capture_output=True, timeout=10,
        )
        require(result.returncode == 0, "Staged entry point failed: " + args[0])
        return result.stdout

    fixture = run("gitball.py", *args)
    require("Arsenal vs Everton" in fixture and "not live" in fixture,
            "Staged default command did not produce its expected fixture.")

    # Use only bundled synthetic data, a temporary quota store, no live
    # connectors or ambient operator configuration.
    config = work / "fixture-config.json"
    config.write_text(json.dumps({
        "synthetic_demo": True, "data": "examples/synthetic.json",
        "source": "synthetic staging fixture", "quota_db": "synthetic.sqlite3",
    }), encoding="utf-8")
    event = {"scope": "group", "addressed": True, "text": "/table 2025-08-17",
             "conversation_id": "fixture-group", "actor_id": "fixture-user"}
    table = run("gitball_gateway.py", "--config", config.name, stdin=json.dumps(event))
    require("Arsenal · 3 pts" in table and "Not official or live." in table,
            "Staged gateway did not produce its expected snapshot table.")
    event["addressed"] = False
    require(not run("gitball_gateway.py", "--config", config.name, stdin=json.dumps(event)),
            "Staged gateway replied to an unaddressed group.")
    synthetic_dm = {
        "platform": "whatsapp", "scope": "direct", "addressed": True,
        "actor_id": "wa:100000000000@s.whatsapp.net",
        "conversation_id": "wa:100000000000@s.whatsapp.net",
    }

    def dm(text):
        return run("gitball_gateway.py", "--config", config.name,
                   stdin=json.dumps({**synthetic_dm, "text": text}))

    for command in ("/favorites", "/myfixtures"):
        require("Private favorites are not enabled" in dm(command),
                "Private favorites must stay off in the staged default config.")
    require("No verified viewing link" in dm("/watch 42 NG"),
            "Unconfigured viewing must not invent a link.")
    require("subscription pilot is not configured" in dm("/follows"),
            "Unconfigured match following must stay off.")
    local_config = json.loads(config.read_text(encoding="utf-8"))
    # Exercise the already-packaged alerts module with a disposable, empty
    # outbox. No real account, configured provider, lookup or dispatch.
    local_config["alerts_db"] = "synthetic-alerts.sqlite3"
    config.write_text(json.dumps(local_config), encoding="utf-8")
    require("no followed matches in the local pilot" in dm("/follows"),
            "Empty staged outbox did not return an empty follow list.")
    return {
        "passed": ["default snapshot fixture", "addressed snapshot table", "group silence",
                   "private favorites off", "unconfigured viewing", "empty local follow list"],
        "copied_files": len(files),
        "not_verified": ["Docker build or base image", "container user or isolation",
                         "network or delivery", "deployment"],
    }


def main():
    try:
        with TemporaryDirectory(prefix="gitball-sports-stage-") as tmp:
            print(json.dumps(stage(ROOT, Path(tmp).resolve())))
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        # Filesystem failures can include private paths; print only operator-safe
        # errors authored by this tool.
        detail = str(exc) if type(exc) is ValueError else "filesystem or process failure"
        print("Sports staging failed: " + detail, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
