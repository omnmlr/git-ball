"""Private, explicit IPv4-loopback MCP Streamable HTTP transport for GitBall."""
import argparse
from contextlib import suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import secrets
import sys
from threading import BoundedSemaphore, Lock
from time import monotonic

from gitball_mcp import MAX_LINE, VERSIONS, ProtocolSession, reply, snapshot_arguments, snapshot_from_args


HTTP_VERSIONS = VERSIONS[:-1]  # The old HTTP+SSE transport is not implemented.
MAX_SESSIONS = 32
SESSION_SECONDS = 600
MAX_HANDLERS = 8
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


class PrivateServer(ThreadingHTTPServer):
    allow_reuse_address = True
    request_queue_size = 8

    def __init__(self, port, snapshot, now=monotonic):
        self.snapshot = snapshot
        self.now = now
        self.sessions = {}
        self.lock = Lock()
        self.slots = BoundedSemaphore(MAX_HANDLERS)
        # Deliberately not configurable beyond the port. No proxy trust.
        super().__init__(("127.0.0.1", port), PrivateHandler)
        self.authority = "127.0.0.1:" + str(self.server_port)

    def start_session(self, request):
        with self.lock:
            now = self.now()
            for token, (_, expiry) in list(self.sessions.items()):
                if expiry <= now:
                    del self.sessions[token]
            if len(self.sessions) >= MAX_SESSIONS:
                return None, None
            state = ProtocolSession(self.snapshot, HTTP_VERSIONS)
            response = state.dispatch(request)
            if not state.protocol:
                return None, response
            token = secrets.token_urlsafe(32)
            self.sessions[token] = (state, now + SESSION_SECONDS)
            return token, response

    def existing(self, token, version, request=None, end=False):
        # Serialize one local snapshot operation at a time to bound CPU and work.
        with self.lock:
            row = self.sessions.get(token)
            now = self.now()
            if row is None or row[1] <= now:
                self.sessions.pop(token, None)
                return 404, None
            state, _ = row
            if version != state.protocol:
                return 400, None
            if end:
                del self.sessions[token]
                return 204, None
            self.sessions[token] = (state, now + SESSION_SECONDS)
            result = state.dispatch(request)
            return (202, None) if result is None else (200, result)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address):
        # Deliberately do not log inputs, headers or client-specific tracebacks.
        pass


class PrivateHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "GitBall"
    sys_version = ""
    timeout = 5

    def log_message(self, fmt, *args):
        pass

    def handle_expect_100(self):
        self.respond(417)
        return False

    def respond(self, code, body=None, **headers):
        data = (json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                if body is not None else b"")
        self.close_connection = True
        try:
            self.send_response(code)
            self.send_header("Connection", "close")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if code != 204:
                self.send_header("Content-Length", str(len(data)))
            if data:
                self.send_header("Content-Type", "application/json; charset=utf-8")
            for key, value in headers.items():
                self.send_header(key.replace("_", "-"), value)
            self.end_headers()
            if data and self.command != "HEAD":
                self.wfile.write(data)
        except (BrokenPipeError, ConnectionError, TimeoutError):
            pass

    def gate(self):
        if self.headers.get_all("Host", []) != [self.server.authority] or "Origin" in self.headers:
            self.respond(403)
        elif self.path != "/mcp":
            self.respond(404)
        elif "Transfer-Encoding" in self.headers or "Content-Encoding" in self.headers:
            self.respond(400)
        else:
            return True
        return False

    def session_values(self):
        tokens = self.headers.get_all("Mcp-Session-Id", [])
        versions = self.headers.get_all("MCP-Protocol-Version", [])
        if not (len(tokens) == 1 and TOKEN.fullmatch(tokens[0]) and
                len(versions) == 1 and versions[0] in HTTP_VERSIONS):
            self.respond(400)
            return None
        return tokens[0], versions[0]

    def do_GET(self):
        if self.gate():
            self.respond(405, Allow="POST, DELETE")

    do_HEAD = do_GET
    do_OPTIONS = do_GET
    do_PUT = do_GET
    do_PATCH = do_GET

    def do_DELETE(self):
        if not self.gate():
            return
        pair = self.session_values()
        if pair is not None:
            code, _ = self.server.existing(*pair, end=True)
            self.respond(code)

    def do_POST(self):
        if not self.gate():
            return
        accept = {value.split(";", 1)[0].strip().lower() for line in self.headers.get_all("Accept", [])
                  for value in line.split(",")}
        if not {"application/json", "text/event-stream"} <= accept:
            self.respond(406)
            return
        ctype = self.headers.get_all("Content-Type", [])
        if len(ctype) != 1 or ctype[0].split(";", 1)[0].strip().lower() != "application/json":
            self.respond(415)
            return
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,10}", lengths[0]):
            self.respond(400)
            return
        size = int(lengths[0])
        if size > MAX_LINE:
            self.respond(413)
            return
        try:
            body = self.rfile.read(size)
            if len(body) != size:
                self.respond(400)
                return
            req = json.loads(body.decode("utf-8"))
        except (UnicodeError, ValueError, RecursionError, TimeoutError):
            self.respond(400, reply(None, code=-32700, message="Parse error"))
            return
        if not isinstance(req, dict) or req.get("jsonrpc") != "2.0" or not isinstance(req.get("method"), str):
            self.respond(400, reply(None, code=-32600, message="Invalid request"))
            return
        if req["method"] == "initialize":
            if "Mcp-Session-Id" in self.headers or "id" not in req:
                self.respond(400)
                return
            token, response = self.server.start_session(req)
            if token:
                self.respond(200, response, Mcp_Session_Id=token)
            elif response:
                self.respond(400, response)
            else:
                self.respond(503)
            return
        pair = self.session_values()
        if pair is not None:
            code, response = self.server.existing(*pair, request=req)
            self.respond(code, response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    snapshot_arguments(parser)
    parser.add_argument("--port", type=int, default=8768, help="Loopback port (0 lets the OS select an unused port).")
    args = parser.parse_args()
    if not (args.port == 0 or 1024 <= args.port <= 65535):
        parser.error("Choose a loopback port from 1024–65535, or 0.")
    snapshot = snapshot_from_args(parser, args)
    try:
        with PrivateServer(args.port, snapshot) as server:
            print(f"GitBall listening on http://{server.authority}/mcp (private loopback only)", file=sys.stderr, flush=True)
            with suppress(KeyboardInterrupt):
                server.serve_forever()
    except OSError:
        parser.exit(2, "Could not bind the requested loopback port. Check it locally.\n")


if __name__ == "__main__":
    main()
