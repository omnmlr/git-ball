"""Exercise the actual stdio process; no network or MCP dependency."""
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from gitball_mcp import Snapshot
import subprocess
import json
import unittest
from xml.etree import ElementTree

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
        self.assertEqual({x["name"] for x in tools}, {"find_fixtures", "find_results", "compute_standings", "report_team_form", "make_result_card"})
        self.assertTrue(all(x["annotations"]["readOnlyHint"] for x in tools))
        result = values[2]["result"]
        data = result["structuredContent"]
        self.assertEqual(json.loads(result["content"][0]["text"]), data)
        self.assertFalse(data["live"])
        self.assertTrue(data["synthetic"])
        self.assertIsNone(data["observed_at"])
        self.assertEqual(data["items"][0]["score"], [0, 0])
        self.assertEqual(data["next_offset"], 1)
        self.assertEqual(data["requested_filter"],
                         {"date_from": "2025-08-16", "date_to": "2025-08-17", "team": None})
        self.assertEqual(values[3]["result"]["structuredContent"]["items"][0]["score"], [0, 1])

    def test_read_only_mcp_app_resource_and_text_fallback(self):
        replies = self.responses(*INIT, rpc(2, "tools/list"), rpc(3, "resources/list"),
                                 rpc(4, "resources/read", {"uri": "ui://gitball/recorded-results-v1.html"}),
                                 rpc(5, "resources/read", {"uri": "ui://gitball/not-a-resource"}))
        result_tool = next(entry for entry in replies[1]["result"]["tools"] if entry["name"] == "find_results")
        table_tool = next(t for t in replies[1]["result"]["tools"] if t["name"] == "compute_standings")
        self.assertEqual(result_tool["_meta"]["ui"], table_tool["_meta"]["ui"])
        listed = replies[2]["result"]["resources"]
        resource = replies[3]["result"]["contents"][0]
        self.assertEqual([r["uri"] for r in listed], [result_tool["_meta"]["ui"]["resourceUri"]])
        self.assertEqual(resource["uri"], listed[0]["uri"])
        self.assertEqual(resource["mimeType"], "text/html;profile=mcp-app")
        self.assertEqual(resource["_meta"]["ui"]["csp"]["connectDomains"], [])
        self.assertIn("ui/notifications/tool-result", resource["text"])
        self.assertIn("textContent", resource["text"])
        self.assertNotIn("<script src=", resource["text"])
        self.assertEqual(replies[4]["error"]["code"], -32602)
        legacy = self.responses(rpc(1, "initialize", {"protocolVersion": "2024-11-05"}), INIT[1],
                                tool(2, "find_results", {"date_from": "2025-08-17", "date_to": "2025-08-17"}))
        result = legacy[1]["result"]
        self.assertNotIn("structuredContent", result)
        self.assertEqual(json.loads(result["content"][0]["text"])["items"][0]["score"], [0, 1])

    def test_recorded_match_card_on_real_stdio_and_legacy_fallback(self):
        args = {"date": "2025-08-16", "home": "Aston Villa", "away": "Newcastle United"}
        found, good, repeat = [x["result"] for x in self.responses(*INIT,
            tool(2, "find_results", {"date_from": args["date"], "date_to": args["date"]}),
            tool(3, "make_result_card", args),
            tool(4, "make_result_card", args))[1:]]
        data = good["structuredContent"]
        self.assertEqual(data["match"]["score"], found["structuredContent"]["items"][0]["score"])
        self.assertEqual(json.loads(good["content"][0]["text"]), data)
        self.assertIn("Aston Villa 0–0 Newcastle United", data["summary"])
        self.assertIn("GitBall synthetic example", data["summary"])
        self.assertIn("Not live", data["summary"])
        self.assertFalse(data["live"])
        self.assertEqual(data["data_mode"], "synthetic")
        artifact = good["content"][1]
        self.assertEqual(artifact, repeat["content"][1])
        self.assertEqual(artifact["type"], "resource")
        self.assertEqual(artifact["resource"]["mimeType"], "image/svg+xml")
        self.assertRegex(artifact["resource"]["uri"], r"^gitball://result-cards/[0-9a-f]{64}\.svg$")
        svg = ElementTree.fromstring(artifact["resource"]["text"])
        self.assertEqual(svg.tag, "{http://www.w3.org/2000/svg}svg")
        self.assertEqual(svg.get("role"), "img")
        self.assertIn("Aston Villa", "".join(svg.itertext()))
        self.assertNotIn("<script", artifact["resource"]["text"])
        legacy = self.responses(rpc(1, "initialize", {"protocolVersion": "2024-11-05"}), INIT[1],
                                tool(2, "make_result_card", args))[1]["result"]
        self.assertNotIn("structuredContent", legacy)
        self.assertEqual(json.loads(legacy["content"][0]["text"]), data)

    def test_reference_style_changes_only_svg_and_preserves_text(self):
        args = {"date": "2025-08-16", "home": "Aston Villa", "away": "Newcastle United"}
        styled = {**args, "style": "reference-dark"}
        listed, default, explicit, alternate = [x["result"] for x in self.responses(*INIT,
            rpc(2, "tools/list"), tool(3, "make_result_card", args),
            tool(4, "make_result_card", {**args, "style": "legacy"}),
            tool(5, "make_result_card", styled))[1:]]
        schema = next(item["inputSchema"] for item in listed["tools"] if item["name"] == "make_result_card")
        self.assertEqual(schema["required"], ["date", "home", "away"])
        self.assertEqual(schema["properties"]["style"]["enum"], ["legacy", "reference-dark"])
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(default, explicit)
        self.assertEqual(alternate["structuredContent"], default["structuredContent"])
        self.assertEqual(alternate["content"][0], default["content"][0])
        a = alternate["content"][1]["resource"]
        d = default["content"][1]["resource"]
        self.assertNotEqual(a["uri"], d["uri"])
        self.assertEqual(a["mimeType"], "image/svg+xml")
        root = ElementTree.fromstring(a["text"])
        self.assertEqual(root.get("viewBox"), "0 0 826 837")
        self.assertIn("No goals.", a["text"])
        self.assertNotIn("Palmer", a["text"])
        self.assertNotIn("gitball.", a["text"])
        self.assertIn("Fictional demo · Not live", a["text"])
        legacy_protocol = self.responses(rpc(1, "initialize", {"protocolVersion": "2024-11-05"}), INIT[1],
                                         tool(2, "make_result_card", styled))[1]["result"]
        self.assertNotIn("structuredContent", legacy_protocol)
        self.assertEqual(legacy_protocol["content"], alternate["content"])

    def test_default_transport_does_not_expose_reference_style(self):
        from datetime import datetime, timezone
        from gitball_mcp import ProtocolSession, Snapshot

        doc = json.loads((ROOT / "examples/synthetic.json").read_text(encoding="utf-8"))
        snapshot = Snapshot(doc, "Synthetic example", timezone.utc, timezone.utc,
                            datetime(2025, 8, 18, tzinfo=timezone.utc), True, None, "Example league")
        session = ProtocolSession(snapshot)
        for frame in INIT:
            session.dispatch(frame)
        schema = next(item["inputSchema"] for item in
                      session.dispatch(rpc(2, "tools/list"))["result"]["tools"]
                      if item["name"] == "make_result_card")
        self.assertNotIn("style", schema["properties"])
        args = {"date": "2025-08-16", "home": "Aston Villa", "away": "Newcastle United"}
        legacy = session.dispatch(tool(3, "make_result_card", args))["result"]
        self.assertIn('0 0 750 520', legacy["content"][1]["resource"]["text"])
        attempt = session.dispatch(tool(4, "make_result_card", {**args, "style": "reference-dark"}))["result"]
        self.assertTrue(attempt["isError"])
        self.assertEqual([item["type"] for item in attempt["content"]], ["text"])

    def test_match_card_rejects_unscored_reversed_absent_replay_day_and_file_arguments(self):
        args = {"date": "2025-08-16", "home": "Aston Villa", "away": "Newcastle United"}
        unsafe = [{**args, "home": "Arsenal", "away": "Everton"},
                  {**args, "home": args["away"], "away": args["home"]},
                  {**args, "date": "2025-08-15"},
                  {**args, "date": "2025-08-18"},
                  {**args, "style": "editorial-dark"},
                  {**args, "style": ["reference-dark"]},
                  {**args, "style": None},
                  {**args, "style": "reference-dark", "output": "/not-an-accepted-file-argument.svg"},
                  {**args, "data": "/not-an-accepted-file-argument.json"}]
        failures = self.responses(*INIT, *(tool(idx, "make_result_card", item)
                                          for idx, item in enumerate(unsafe, start=2)))
        for entry in failures[1:]:
            result = entry["result"]
            self.assertTrue(result["isError"])
            self.assertNotIn("structuredContent", result)
            self.assertEqual([item["type"] for item in result["content"]], ["text"])
            self.assertNotIn("/not-an-accepted-file-argument", result["content"][0]["text"])

    def test_unconfirmed_fixture_not_live_and_team_filter_is_exact(self):
        values = self.responses(*INIT,
             tool(2, "find_fixtures", {"date_from": "2025-08-16", "date_to": "2025-08-16", "team": "Arsenal"}),
             tool(3, "find_fixtures", {"date_from": "2025-08-16", "date_to": "2025-08-16", "team": "Arsenal fake"}))
        result = values[1]["result"]["structuredContent"]["items"][0]
        self.assertEqual(result["status"], "past_kickoff_unconfirmed")
        self.assertTrue(result["kickoff"].endswith("+01:00"))
        self.assertEqual(values[2]["result"]["structuredContent"]["total"], 0)

    def test_analytics_wired_to_shared_module(self):
        messages = self.responses(*INIT,
            tool(2, "compute_standings", {"through": "2025-08-17", "limit": 1}),
            tool(3, "report_team_form", {"through": "2025-08-17", "team": "Arsenal",
                                         "opponent": "Manchester United"}))
        table, form = (row["result"]["structuredContent"] for row in messages[1:])
        self.assertEqual(table["kind"], "derived_snapshot_table")
        self.assertEqual(table["table"][0]["team"], "Arsenal")
        self.assertEqual(table["table"][0]["points"], 3)
        self.assertEqual(table["next_offset"], 1)
        self.assertEqual(form["kind"], "head_to_head")
        self.assertEqual(form["sample_away"]["won"], 1)
        self.assertEqual(form["sample_home"]["played"], 0)
        self.assertFalse(form["live"])
        self.assertTrue(form["synthetic"])

    def test_analytics_window_on_actual_stdio(self):
        common = {"through": "2025-08-17", "team": "Arsenal"}
        messages = self.responses(*INIT, rpc(2, "tools/list"),
            tool(3, "report_team_form", {**common, "since": "2025-08-17", "limit": 1}),
            tool(4, "report_team_form", {**common, "since": "2025-08-18"}))
        form_schema = next(s for s in messages[1]["result"]["tools"] if s["name"] == "report_team_form")
        self.assertIn("since", form_schema["inputSchema"]["properties"])
        form = messages[2]["result"]["structuredContent"]
        self.assertEqual(form["since_source_date"], "2025-08-17")
        self.assertEqual(form["through_source_date"], "2025-08-17")
        self.assertEqual(form["period_away"]["won"], 1)
        self.assertFalse(form["live"])
        self.assertTrue(messages[3]["result"]["isError"])

    def test_analytics_uses_source_date_and_replay_bound(self):
        interim = run(*INIT, tool(2, "compute_standings", {"through": "2025-08-17"}),
                      extra=("--as-of", "2025-08-16T18:00:00+01:00", "--timezone", "Pacific/Auckland"))
        frames = [json.loads(line) for line in interim.stdout.splitlines()]
        data = frames[-1]["result"]["structuredContent"]
        self.assertEqual(data["requested_through"], "2025-08-17")
        self.assertEqual(data["through_source_date"], "2025-08-16")
        self.assertEqual(data["counted_results"], 1)

    def test_current_clock_advances_for_existing_snapshot(self):
        times = iter([datetime(2025, 8, 16, 17, 59, tzinfo=timezone.utc),
                      datetime(2025, 8, 16, 18, 1, tzinfo=timezone.utc)])
        zone = ZoneInfo("Europe/London")
        doc = json.loads((ROOT / "examples/synthetic.json").read_text())
        snapshot = Snapshot(doc, "Synthetic", zone, zone, None, True, None, "Test",
                            now=lambda: next(times))
        params = {"date_from": "2025-08-16", "date_to": "2025-08-16", "team": "Arsenal"}
        before, after = (snapshot.query("find_fixtures", params) for _ in range(2))
        self.assertEqual(before["items"][0]["status"], "scheduled_snapshot")
        self.assertEqual(after["items"][0]["status"], "past_kickoff_unconfirmed")
        self.assertEqual(before["clock"], "current")
        self.assertLess(before["as_of"], after["as_of"])

    def test_source_conflicts_excluded_without_breaking_unrelated_fixture_lookup(self):
        zone = ZoneInfo("Europe/London")
        doc = json.loads((ROOT / "examples/synthetic.json").read_text())
        doc["matches"].append({**doc["matches"][1], "score": [6, 0]})
        snapshot = Snapshot(doc, "Synthetic", zone, zone, datetime(2025, 8, 18, tzinfo=zone),
                            True, None, "Test")
        result = snapshot.query("find_results", {"date_from": "2025-08-16", "date_to": "2025-08-17"})
        table = snapshot.query("compute_standings", {"through": "2025-08-17"})
        self.assertEqual(result["conflicting_fixtures_excluded"], 1)
        self.assertEqual(result["items"][0]["score"], (0, 0))
        self.assertEqual(result["total"], 1)
        self.assertEqual(table["conflicting_fixtures_excluded"], 1)
        self.assertEqual(table["counted_results"], 1)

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
