"""Loopback-only acceptance for HTTP lifecycle, policy and bounded sessions."""
from contextlib import contextmanager
from http.client import HTTPConnection, RemoteDisconnected
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
from socket import create_connection
from threading import Thread
from time import monotonic, sleep
import unittest
from unittest.mock import patch
from datetime import datetime, timezone

from gitball_mcp import Snapshot
from gitball_mcp_http import HTTP_VERSIONS, MAX_HEADERS, MAX_SESSIONS, SESSION_SECONDS, PrivateServer

BASIC = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": HTTP_VERSIONS[0]}}
READY = {"jsonrpc": "2.0", "method": "notifications/initialized"}


@contextmanager
def pilot(now=None, *, request_seconds=5):
    zone = timezone.utc
    snapshot = Snapshot({"matches": [{"date": "2025-08-15",
        "team1": "Demo Home", "team2": "Demo Away", "score": [2, 0]}]},
        "Synthetic HTTP example", zone, zone, datetime(2025, 8, 16, tzinfo=zone), True, None, "Example")
    with PrivateServer(0, snapshot, now=now or (lambda: 10),
                       request_seconds=request_seconds) as server:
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


def handlers(server, count):
    end = monotonic() + 2
    while monotonic() < end:
        with server.active_lock:
            if len(server.active) == count:
                return
        sleep(0.005)
    raise AssertionError(f"Expected {count} active handlers")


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

    def test_shared_header_and_response_budgets_keep_local_service_available(self):
        with pilot() as p:
            size = MAX_HEADERS // 2
            code, _, response = exchange(p, payload=INIT, headers={
                "X-Test-Client-Note-A": "a" * size, "X-Test-Client-Note-B": "b" * size})
            self.assertEqual((code, response), (431, b""))
            handlers(p, 0)
            h = start(p)
            self.assertEqual(exchange(p, payload=READY, headers=h)[0], 202)
            with patch("gitball_mcp_http.MAX_RESPONSE", 64):
                code, _, output = exchange(p, payload={"jsonrpc": "2.0", "id": 2,
                    "method": "tools/list"}, headers=h)
                self.assertEqual((code, output), (503, b""))
            self.assertEqual(exchange(p, payload={"jsonrpc": "2.0", "id": 3,
                "method": "tools/list"}, headers=h)[0], 200)

    def test_absolute_deadline_expires_idle_io_and_bounded_state_wait(self):
        with pilot(request_seconds=0.2) as p:
            with create_connection(("127.0.0.1", p.server_port), timeout=2) as idle:
                handlers(p, 1)
                # Close from the server, well before the ordinary five-second I/O timeout.
                self.assertEqual(idle.recv(1), b"")
            handlers(p, 0)
            before = monotonic()
            with p.lock, self.assertRaises((RemoteDisconnected, ConnectionResetError)):
                exchange(p, payload=INIT)
            self.assertLess(monotonic() - before, 1.5)
            handlers(p, 0)
            self.assertEqual(len(p.sessions), 0)
            self.assertIsNotNone(start(p))

    def test_small_handler_cap_and_shutdown_disconnect_waiting_clients(self):
        with patch("gitball_mcp_http.MAX_HANDLERS", 2), pilot(request_seconds=4) as p:
            with create_connection(("127.0.0.1", p.server_port), timeout=2) as a, \
                 create_connection(("127.0.0.1", p.server_port), timeout=2) as b:
                handlers(p, 2)
                # One ordinary third client is closed before it acquires a worker.
                with create_connection(("127.0.0.1", p.server_port), timeout=2) as extra:
                    self.assertEqual(extra.recv(1), b"")
                handlers(p, 2)
                before = monotonic()
                p.shutdown()
                p.server_close()
                self.assertLess(monotonic() - before, 1.5)
                handlers(p, 0)
                self.assertEqual(a.recv(1), b"")
                self.assertEqual(b.recv(1), b"")

    @unittest.skipUnless(os.name == "posix", "POSIX signal / pipe readiness")
    def test_cli_sigterm_drains_local_http_workers(self):
        root = Path(__file__).resolve().parents[1]
        command = [sys.executable, "gitball_mcp_http.py", "--port", "0",
                   "--data", "examples/synthetic.json", "--source", "Demo", "--synthetic"]
        with subprocess.Popen(command, cwd=root, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL) as process:
            try:
                self.assertTrue(select.select([process.stderr], [], [], 3)[0], "No startup message")
                opened = process.stderr.readline().decode("utf-8")
                found = re.search(r"127\.0\.0\.1:(\d+)/mcp", opened)
                self.assertIsNotNone(found, opened)
                with create_connection(("127.0.0.1", int(found[1])), timeout=2) as client:
                    process.terminate()
                    self.assertEqual(process.wait(timeout=2), 0)
                    try:
                        self.assertEqual(client.recv(1), b"")
                    except ConnectionResetError:
                        pass  # Socket was still waiting for admission when shutdown started.
            finally:
                if process.poll() is None:
                    process.kill()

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
