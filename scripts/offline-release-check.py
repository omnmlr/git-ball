"""Synthetic GitBall rehearsal through its real local entry points."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
FIXTURE = "examples/synthetic.json"
NOW = "2025-08-16T18:30:00+01:00"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    node = shutil.which("node", path=os.environ.get("PATH", os.defpath))
    require(node, "Install Node.js for the offline WhatsApp preflight.")
    previous_mask = os.umask(0o077)
    with TemporaryDirectory(prefix="gitball-offline-") as directory:
        work = Path(directory).resolve()
        env = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(work),
               "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "TZ": "UTC",
               # A synthetic string used only by the local CLI gate, never sent or printed.
               "GITBALL_QUOTA_KEY": "gitball-test-only-not-a-real-credential"}

        def run(label, *args, stdin=""):
            sub = subprocess.run(args, cwd=ROOT, env=env, input=stdin,
                                 text=True, capture_output=True, timeout=12)
            require(sub.returncode == 0, label + " exited " + str(sub.returncode))
            return sub.stdout

        demo = run("football CLI", PY, "gitball.py", "--data", FIXTURE, "--source", "Synthetic example",
                   "--now", NOW, "--ask", "Who dey play today?")
        require("Arsenal vs Everton" in demo and "not live" in demo, "Synthetic fixtures or source missing.")

        cfg = json.loads((ROOT / "examples/gateway.json").read_text())
        cfg["quota_db"] = str(work / "chat.sqlite3")
        config = work / "gateway.json"
        config.write_text(json.dumps(cfg))
        msg = {"scope": "group", "addressed": False, "text": "/table",
               "conversation_id": "synthetic-chat", "actor_id": "synthetic-person"}
        message = lambda: run("shared gateway", PY, "gitball_gateway.py",
                              "--config", str(config), stdin=json.dumps(msg))
        require(not message(), "A group not addressing GitBall received a reply.")
        msg.update(addressed=True)
        table = message()
        require("Not official or live." in table and "Source: synthetic example" in table,
                "Computed table did not preserve its scope.")
        require("pts" in table, "The table yielded no recorded score rows.")

        discord = json.loads(run("Discord fixture", PY, "-m", "adapters.discord.fixture",
                                 "--config", str(config), "--now", NOW, "--allow-channel", "1001",
                                 stdin=(ROOT / "adapters/discord/fixture.guild.json").read_text()))
        require(discord["data"]["flags"] & 64 and not discord["data"]["allowed_mentions"]["parse"],
                "The Discord fixture reply was not ephemeral and mention-safe.")

        telegram = json.loads(run("Telegram fixture", PY, "-m", "adapters.telegram.rehearsal"))
        require(telegram["send_attempts"] == 1 and telegram["topic_preserved"]
                and telegram["ambiguous_send_retries"] == 0 and not telegram["live_delivery_verified"],
                "The Telegram fixture did not preserve offline routing or send boundaries.")

        private_cfg = cfg | {"synthetic_demo": False, "data": str(ROOT / FIXTURE),
                             "quota_db": str(work / "preflight.sqlite3")}
        config.write_text(json.dumps(private_cfg))
        session = work / "unused-session"
        run("WhatsApp offline preflight", node, "adapters/whatsapp/run.mjs",
            "--preflight", "--config", str(config), "--session", str(session),
            "--allow-chat", "100000000000@s.whatsapp.net")
        require(not session.exists(), "The offline preflight created account state.")

        def rpc(method, params, request_id=None):
            row = {"jsonrpc": "2.0", "method": method, "params": params}
            if request_id is not None:
                row["id"] = request_id
            return json.dumps(row)

        packets = "\n".join((rpc("initialize", {"protocolVersion": "2025-11-25",
                                                "capabilities": {}, "clientInfo": {"name": "release-fixture", "version": "1"}}, 1),
                              rpc("notifications/initialized", {}), rpc("tools/list", {}, 2),
                              rpc("tools/call", {"name": "find_results", "arguments": {
                                  "date_from": "2025-08-16", "date_to": "2025-08-16"}}, 3))) + "\n"
        stream = run("stdio MCP", PY, "gitball_mcp.py", "--data", FIXTURE, "--source", "Synthetic example",
                     "--synthetic", "--as-of", NOW, stdin=packets)
        init, listing, answer = (json.loads(line)["result"] for line in stream.splitlines())
        require(init["serverInfo"]["name"] == "GitBall", "Unexpected MCP server.")
        require({"find_results", "compute_standings"} <= {tool["name"] for tool in listing["tools"]},
                "Missing snapshot MCP tools.")
        result = answer["structuredContent"]
        require(result["synthetic"] and not result["live"] and
                any(row["home"] == "Aston Villa" and row["score"] == [0, 0] for row in result["items"]),
                "MCP did not return the expected synthetic completed result.")

        card = ET.fromstring(run("SVG renderer", PY, "-m", "graphics.cards", "graphics/samples/demo-fixture.json"))
        require(card.tag == "{http://www.w3.org/2000/svg}svg" and len(ET.tostring(card)) < 100_000,
                "Invalid or unexpectedly large source-labelled fixture card.")

        def alerts(clock, *limits):
            return json.loads(run("alert rehearsal", PY, "match_event_fixture_delivery.py",
                                  "--db", str(work / "alerts.sqlite3"), "--consent-demo-group",
                                  "--at", clock, "--replay", "examples/match-events-demo.json", *limits))

        first = alerts("2026-01-08T20:54:00Z", "--limit", "1")
        second = alerts("2026-01-08T20:54:12Z")
        third = alerts("2026-01-08T20:54:24Z")
        deliveries = first["delivery"]["local_receipts"] + second["delivery"]["local_receipts"]
        require([row["kind"] for row in deliveries] == ["goal", "goal_overturned", "fulltime"]
                and second["replay"]["duplicates"] == 6 and not third["delivery"]["local_receipts"], "Alert restart lost, reordered, or duplicated a receipt.")

    os.umask(previous_mask)
    print(json.dumps({
        "passed": ["synthetic fixture and status", "quiet addressed-only messaging", "snapshot table",
                   "offline Discord", "offline Telegram topic and send handling", "offline WhatsApp preflight", "stdio MCP result",
                   "fixture SVG", "ordered and deduplicated alert restart"],
        "not_verified": ["live matches", "real messaging accounts", "public hosting", "consumer MCP UI"],
    }))


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, subprocess.TimeoutExpired, ET.ParseError) as exc:
        raise SystemExit(f"Offline rehearsal failed: {exc}") from None
