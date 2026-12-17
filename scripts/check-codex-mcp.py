"""Check a local Codex MCP installation without loading ambient credentials."""

import argparse
import json
import os
from pathlib import Path
from queue import Empty, Queue
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic


def check(data, source, native_call):
    codex = shutil.which("codex")
    if codex is None:
        raise ValueError("An installed Codex CLI is required; nothing was installed.")
    server = Path(__file__).resolve().parents[1] / "gitball_mcp.py"
    with TemporaryDirectory(prefix="gitball-codex-") as temp:
        root = Path(temp)
        env = {"PATH": os.defpath, "LANG": "C.UTF-8", "CODEX_NO_UPDATE": "1"}
        for key in ("HOME", "CODEX_HOME", "TMPDIR", "XDG_RUNTIME_DIR",
                    "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
            directory = root / key.lower()
            directory.mkdir(mode=0o700)
            env[key] = str(directory)
        project = root / "project"
        project.mkdir(mode=0o700)
        opts = {"cwd": project, "env": env, "text": True}
        subprocess.run([codex, "--version"], check=True, timeout=30, **opts)
        subprocess.run([codex, "mcp", "add", "gitball", "--", sys.executable,
                        str(server), "--data", str(data), "--source", source],
                       check=True, timeout=30, **opts)
        config = json.loads(subprocess.check_output(
            [codex, "mcp", "get", "gitball", "--json"], timeout=30, **opts))
        if not config["enabled"] or config["transport"]["type"] != "stdio":
            raise ValueError("The separate CLI process did not read an enabled STDIO registration.")
        print("PASS: STDIO configuration persisted in the disposable Codex home.", flush=True)

        with subprocess.Popen([codex, "app-server", "--stdio"], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, **opts) as proc:
            replies = Queue()

            def read_responses():
                for line in proc.stdout:
                    replies.put(line)
                replies.put(None)

            Thread(target=read_responses, daemon=True).start()

            def send(method, params, request_id=None):
                request = dict(method=method, params=params)
                if request_id is not None:
                    request["id"] = request_id
                proc.stdin.write(json.dumps(request) + "\n")
                proc.stdin.flush()
                if request_id is None:
                    return None
                deadline = monotonic() + 30
                while True:
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        raise Empty()
                    line = replies.get(timeout=remaining)
                    if line is None:
                        raise ValueError(f"No App Server response for {method}.")
                    response = json.loads(line)
                    if response.get("id") == request_id:
                        if "error" in response:
                            raise ValueError(f"{method}: {response['error']['message']}")
                        return response["result"]

            try:
                send("initialize", {"clientInfo": {"name": "gitball_local_check", "version": "1"}}, 1)
                send("initialized", {})
                statuses = send("mcpServerStatus/list", {"detail": "full"}, 2)["data"]
                status = next((item for item in statuses if item["name"] == "gitball"), {})
                if status.get("serverInfo", {}).get("name") != "GitBall" or not {
                    "find_fixtures", "find_results"
                }.issubset(status.get("tools", {})):
                    raise ValueError("App Server did not discover GitBall and its fixture/result schemas.")
                print("PASS: App Server discovered GitBall and its fixture/result tools.", flush=True)
                if not native_call:
                    return
                thread = send("thread/start", {"cwd": str(project)}, 3)["thread"]
                result = send("mcpServer/tool/call", {
                    "threadId": thread["id"], "server": "gitball", "tool": "find_results",
                    "arguments": {"date_from": "2024-08-16", "date_to": "2024-08-16"},
                }, 4)
                if result.get("isError"):
                    raise ValueError("GitBall returned a tool-level error.")
                search = result.get("structuredContent") or {}
                expected = any(
                    row.get("home") == "Manchester United FC" and row.get("away") == "Fulham FC"
                    and row.get("score") == [1, 0] and row.get("status") == "recorded_full_time"
                    for row in search.get("items", [])
                )
                if (not expected or search.get("synthetic") is not False
                        or search.get("live") is not False or search.get("source") != source):
                    # Preserve the server's actual output to help inspect a schema or data mismatch.
                    print(json.dumps(result, ensure_ascii=False))
                    raise ValueError("App Server did not return the expected historical fixture.")
                print(json.dumps(result, ensure_ascii=False))
                print("PASS: Native, direct App Server tool call. No model turn was sent.")
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="local OpenFootball 2024–25 Premier League snapshot")
    parser.add_argument("--call", action="store_true", help="attempt a direct tool call, not a model turn")
    args = parser.parse_args()
    try:
        check(args.data.resolve(strict=True), "OpenFootball 2024–25 Premier League", args.call)
    except (ValueError, KeyError, OSError, Empty, subprocess.SubprocessError) as exc:
        parser.exit(1, f"BLOCKED: {exc or 'App Server response timed out'}\n")


if __name__ == "__main__":
    main()
