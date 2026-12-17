"""Loopback-only acceptance for HTTP lifecycle, policy and bounded sessions."""
from contextlib import contextmanager
from http.client import HTTPConnection
import json
from threading import Thread
import unittest
from datetime import datetime, timezone

from gitball_mcp import Snapshot
from gitball_mcp_http import HTTP_VERSIONS, MAX_SESSIONS, SESSION_SECONDS, PrivateServer

BASIC = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": HTTP_VERSIONS[0]}}
READY = {"jsonrpc": "2.0", "method": "notifications/initialized"}


@contextmanager
def pilot(now=None):
    zone = timezone.utc
    snapshot = Snapshot({"matches": [{"date": "2025-08-15",
        "team1": "Demo Home", "team2": "Demo Away", "score": [2, 0]}]},
        "Synthetic HTTP example", zone, zone, datetime(2025, 8, 16, tzinfo=zone), True, None, "Example")
    with PrivateServer(0, snapshot, now=now or (lambda: 10)) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join(timeout=1)


def exchange(server, method="POST", path="/mcp", payload=None, headers=None):
    c = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
    try:
        c.request(method, path, body=json.dumps(payload) if payload is not None else None,
                  headers={**BASIC, **(headers or {})})
        r = c.getresponse()
        return r.status, dict(r.getheaders()), r.read()
    finally:
        c.close()


def start(server):
    status, headers, body = exchange(server, payload=INIT)
    assert status == 200
    response = json.loads(body)
    return {"Mcp-Session-Id": headers["Mcp-Session-Id"],
            "MCP-Protocol-Version": response["result"]["protocolVersion"]}


class TestPrivateStreamableHttp(unittest.TestCase):
    def test_lifecycle_and_result_uses_new_connections(self):
        with pilot() as p:
            self.assertEqual(p.server_address[0], "127.0.0.1")
            h = start(p)
            self.assertEqual(exchange(p, payload=READY, headers=h)[0], 202)
            code, headers, body = exchange(p, payload={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, headers=h)
            self.assertEqual(code, 200)
            self.assertEqual(headers["Cache-Control"], "no-store")
            self.assertIn("find_results", {row["name"] for row in json.loads(body)["result"]["tools"]})
            call = {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                    "params": {"name": "find_results", "arguments": {"date_from": "2025-08-15",
                                                                     "date_to": "2025-08-15"}}}
            code, _, body = exchange(p, payload=call, headers=h)
            self.assertEqual(code, 200)
            data = json.loads(body)["result"]["structuredContent"]
            self.assertEqual(data["items"][0]["score"], [2, 0])
            self.assertFalse(data["live"])
            self.assertEqual(exchange(p, method="GET", headers=h)[0], 405)
            self.assertEqual(exchange(p, method="DELETE", headers=h)[0], 204)
            self.assertEqual(exchange(p, payload=call, headers=h)[0], 404)

    def test_policy_and_size_guard(self):
        with pilot() as p:
            for headers, status in (
                ({"Origin": "https://example.org"}, 403),
                ({"Host": "example.org"}, 403),
                ({"Content-Type": "text/plain"}, 415),
                ({"Accept": "application/json"}, 406),
                ({"Content-Length": "65537"}, 413),
            ):
                with self.subTest(headers=headers):
                    self.assertEqual(exchange(p, payload=INIT, headers=headers)[0], status)
            self.assertEqual(exchange(p, path="/healthz", payload=INIT)[0], 404)
            self.assertEqual(exchange(p, payload=READY)[0], 400)
            self.assertEqual(len(p.sessions), 0)

    def test_session_expiry_cap_and_reconnect(self):
        clock = [10]
        with pilot(now=lambda: clock[0]) as p:
            first = start(p)
            self.assertEqual(exchange(p, payload=READY,
                headers={**first, "MCP-Protocol-Version": "2025-03-26"})[0], 400)
            for _ in range(MAX_SESSIONS - 1):
                start(p)
            self.assertEqual(exchange(p, payload=INIT)[0], 503)
            clock[0] += SESSION_SECONDS
            self.assertEqual(exchange(p, payload=READY, headers=first)[0], 404)
            second = start(p)
            self.assertNotEqual(first["Mcp-Session-Id"], second["Mcp-Session-Id"])
            self.assertEqual(exchange(p, payload=READY, headers=second)[0], 202)


if __name__ == "__main__":
    unittest.main()
