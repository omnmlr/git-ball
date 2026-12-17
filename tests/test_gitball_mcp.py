"""Exercise the actual stdio process; no network or MCP dependency."""
from pathlib import Path
import subprocess
import json
import unittest

ROOT = Path(__file__).resolve().parents[1]


def rpc(number, method, params=None):
    return {"jsonrpc": "2.0", "id": number, "method": method, "params": params or {}}


def tool(n, name, args):
    return rpc(n, "tools/call", {"name": name, "arguments": args})


def run(*frames, extra=()):
    command = ["python3", "gitball_mcp.py", "--data", "examples/synthetic.json",
               "--source", "GitBall synthetic example", "--synthetic",
               "--as-of", "2025-08-18T21:00:00+01:00", *extra]
    return subprocess.run(command, cwd=ROOT, input=b"".join(
        frame if isinstance(frame, bytes) else (json.dumps(frame) + "\n").encode()
        for frame in frames), capture_output=True, timeout=5)


INIT = (rpc(1, "initialize", {"protocolVersion": "2025-11-25"}),
        {"jsonrpc": "2.0", "method": "notifications/initialized"})


class TestGitBallMcp(unittest.TestCase):
    def responses(self, *frames):
        proc = run(*frames)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, b"")
        return [json.loads(line) for line in proc.stdout.splitlines()]

    def test_full_lifecycle_and_results(self):
        values = self.responses(*INIT, rpc(2, "tools/list"), tool(3, "find_results",
            {"date_from": "2025-08-16", "date_to": "2025-08-17", "limit": 1}),
            tool(4, "find_results", {"date_from": "2025-08-16", "date_to": "2025-08-17", "offset": 1}),
            rpc("ping", "ping"))
        self.assertEqual([x["id"] for x in values], [1, 2, 3, 4, "ping"])
        self.assertEqual(values[0]["result"]["serverInfo"]["name"], "GitBall")
        tools = values[1]["result"]["tools"]
        self.assertEqual({x["name"] for x in tools}, {"find_fixtures", "find_results"})
        self.assertTrue(all(x["annotations"]["readOnlyHint"] for x in tools))
        result = values[2]["result"]
        data = result["structuredContent"]
        self.assertEqual(json.loads(result["content"][0]["text"]), data)
        self.assertFalse(data["live"])
        self.assertTrue(data["synthetic"])
        self.assertIsNone(data["observed_at"])
        self.assertEqual(data["items"][0]["score"], [0, 0])
        self.assertEqual(data["next_offset"], 1)
        self.assertEqual(values[3]["result"]["structuredContent"]["items"][0]["score"], [0, 1])

    def test_unconfirmed_fixture_not_live_and_team_filter_is_exact(self):
        values = self.responses(*INIT,
             tool(2, "find_fixtures", {"date_from": "2025-08-16", "date_to": "2025-08-16", "team": "Arsenal"}),
             tool(3, "find_fixtures", {"date_from": "2025-08-16", "date_to": "2025-08-16", "team": "Arsenal fake"}))
        result = values[1]["result"]["structuredContent"]["items"][0]
        self.assertEqual(result["status"], "past_kickoff_unconfirmed")
        self.assertTrue(result["kickoff"].endswith("+01:00"))
        self.assertEqual(values[2]["result"]["structuredContent"]["total"], 0)

    def test_error_and_closed_surface(self):
        values = self.responses(b"[not-json]\n", rpc(0, "tools/list"), *INIT,
            tool(2, "admin_read", {}), tool(3, "find_results", {"data": "/private"}),
            tool(4, "find_results", {"date_from": "2025-08-11", "date_to": "2025-10-31"}),
            tool(5, "find_results", {"date_from": "2025-08-16", "date_to": "2025-08-16", "limit": True}))
        self.assertEqual([x.get("error", {}).get("code") for x in values[:4]], [-32700, -32002, None, -32602])
        self.assertTrue(all(x["result"]["isError"] for x in values[4:]))
        self.assertNotIn("/private", json.dumps(values))

    def test_overlong_frame_exits_without_unbounded_drain(self):
        proc = run(b" " * 65537 + b"\n", *INIT)
        self.assertEqual((proc.returncode, proc.stdout), (0, b""))

    def test_missing_snapshot_exits_without_printing_path(self):
        proc = run(extra=("--data", "/tmp/gitball-test-does-not-exist"))
        self.assertEqual((proc.returncode, proc.stdout), (2, b""))
        self.assertNotIn(b"/tmp/", proc.stderr)


if __name__ == "__main__":
    unittest.main()
