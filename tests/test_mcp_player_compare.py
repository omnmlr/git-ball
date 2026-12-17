"""Operator-only availability and typed argument boundaries for player comparison."""
from datetime import timezone
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock

from gitball_mcp import ProtocolSession, Snapshot

ROOT = Path(__file__).resolve().parents[1]


def session(player_rollup=None, version="2025-11-25"):
    snapshot = Snapshot({"matches": []}, "Synthetic fixture", timezone.utc, timezone.utc,
                        None, True, None, "Fixture", player_rollup=player_rollup)
    s = ProtocolSession(snapshot)
    s.dispatch({"jsonrpc": "2.0", "method": "initialize", "id": 1,
                "params": {"protocolVersion": version}})
    s.dispatch({"jsonrpc": "2.0", "method": "notifications/initialized"})
    return s


def rpc(s, method, params=None):
    return s.dispatch({"jsonrpc": "2.0", "method": method, "id": 2, "params": params or {}})


def call(s, args):
    return rpc(s, "tools/call", {"name": "compare_players", "arguments": args})


class TestPlayerCompareMcp(unittest.TestCase):
    def test_unconfigured_tool_is_hidden_and_unavailable(self):
        s = session()
        self.assertNotIn("compare_players", [t["name"] for t in rpc(s, "tools/list")["result"]["tools"]])
        self.assertEqual(call(s, {"players": ["1", "2"]})["error"]["code"], -32602)

    def test_verified_reader_is_opt_in_and_returns_read_only_report_with_text(self):
        reader = Mock()
        reader.compare.return_value = {"snapshot": "historical", "year": 2018,
                                       "players": [{"player": "Fixture 1"}, {"player": "Fixture 2"}],
                                       "sources": {"attribution": "Fixture only"}}
        for version in ("2025-11-25", "2024-11-05"):
            with self.subTest(version=version):
                s = session(reader, version)
                entry = next(t for t in rpc(s, "tools/list")["result"]["tools"] if t["name"] == "compare_players")
                self.assertTrue(entry["annotations"]["readOnlyHint"])
                self.assertFalse(entry["inputSchema"]["additionalProperties"])
                result = call(s, {"players": ["1", "2"]})["result"]
                data = json.loads(result["content"][0]["text"])
                self.assertFalse(data["live"])
                self.assertEqual(data["snapshot"], "historical")
                if version != "2024-11-05":
                    self.assertEqual(data, result["structuredContent"])
                else:
                    self.assertNotIn("structuredContent", result)
                reader.compare.assert_called_with(["1", "2"])

    def test_wrong_selectors_and_extra_arguments_never_reach_the_rollup(self):
        reader = Mock()
        s = session(reader)
        for args in ({}, {"players": ["1"]}, {"players": ["1"] * 5}, {"players": [1, 2]},
                     {"players": ["1", ""]}, {"players": ["1", "a" * 161]},
                     {"players": ["1", "2"], "path": "/not-an-input"},
                     {"players": ["1", "2"], "url": "https://example.org/data"}):
            with self.subTest(args=args):
                self.assertTrue(call(s, args)["result"]["isError"])
        reader.compare.assert_not_called()

    def test_unrelated_analytics_package_does_not_shadow_gitball(self):
        with tempfile.TemporaryDirectory() as name:
            foreign = Path(name) / "analytics"
            foreign.mkdir()
            (foreign / "__init__.py").write_text(
                'raise RuntimeError("Unrelated analytics package loaded")\n', encoding="utf-8")
            invalid = Path(name) / "invalid.json"
            invalid.write_text('{"schema":"wrong"}', encoding="utf-8")
            env = {**os.environ, "PYTHONPATH": name}
            for entry in ("gitball_mcp.py", "gitball_mcp_http.py"):
                runner = [sys.executable, str(ROOT / entry)]
                with self.subTest(entry=entry):
                    help_result = subprocess.run(runner + ["--help"], cwd=name, env=env,
                                                 capture_output=True, timeout=5)
                    self.assertEqual(help_result.returncode, 0, help_result.stderr)
                    self.assertIn(b"--player-rollup", help_result.stdout)
                    configured = subprocess.run(runner + ["--data", str(ROOT / "examples/synthetic.json"),
                        "--source", "Synthetic", "--player-rollup", str(invalid)], cwd=name, env=env,
                        input=b"", capture_output=True, timeout=5)
                    self.assertEqual(configured.returncode, 2, configured.stderr)
                    self.assertIn(b"optional historical player rollup", configured.stderr)
                    self.assertNotIn(b"Unrelated analytics package", configured.stderr)

    def test_invalid_config_fails_closed_on_both_entry_points(self):
        with tempfile.TemporaryDirectory() as name:
            invalid = Path(name) / "not-a-historical-index.json"
            invalid.write_text('{"schema":"not-a-player-rollup"}', encoding="utf-8")
            for entry in ("gitball_mcp.py", "gitball_mcp_http.py"):
                for filename in (str(invalid), invalid.name):
                    with self.subTest(entry=entry, filename=filename):
                        p = subprocess.run([sys.executable, entry, "--data", "examples/synthetic.json",
                                            "--source", "Synthetic", "--player-rollup", filename],
                                           cwd=ROOT, capture_output=True, input=b"", timeout=5)
                        self.assertEqual(p.returncode, 2)
                        self.assertEqual(p.stdout, b"")
                        self.assertIn(b"optional historical player rollup", p.stderr)
                        self.assertNotIn(filename.encode(), p.stderr)
                        self.assertNotIn(b"listening", p.stderr)
