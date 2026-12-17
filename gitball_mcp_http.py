"""Private, explicit IPv4-loopback MCP Streamable HTTP transport for GitBall."""
import argparse
from contextlib import contextmanager, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import secrets
import signal
import socket
import sys
from threading import BoundedSemaphore, Lock, Timer
from time import monotonic

from gitball_mcp import MAX_LINE, VERSIONS, ProtocolSession, reply, snapshot_arguments, snapshot_from_args


HTTP_VERSIONS = VERSIONS[:-1]  # The old HTTP+SSE transport is not implemented.
MAX_SESSIONS = 32
SESSION_SECONDS = 600
MAX_HANDLERS = 8
REQUEST_SECONDS = 5.0
MAX_HEADERS = 16 * 1024
MAX_RESPONSE = 256 * 1024
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


class HeaderLimit(ValueError):
    """Request line and headers exceeded their shared budget."""


class HeaderReader:
    """Count bytes consumed by request/header readline calls, not body reads."""

    def __init__(self, stream):
        self.stream = stream
        self.remaining = MAX_HEADERS

    def readline(self, size=-1):
        cap = self.remaining + 1
        data = self.stream.readline(cap if size < 0 else min(size, cap))
        self.remaining -= len(data)
        if self.remaining < 0:
            raise HeaderLimit
        return data

    def read(self, size):
        return self.stream.read(size)

    def close(self):
        self.stream.close()


def stop_io(request):
    # Safe to call concurrently or after normal closure.
    with suppress(OSError):
        request.shutdown(socket.SHUT_RDWR)


class PrivateServer(ThreadingHTTPServer):
    allow_reuse_address = True
    request_queue_size = 8
    daemon_threads = False
    block_on_close = True

    def __init__(self, port, snapshot, now=monotonic, *, request_seconds=REQUEST_SECONDS):
        self.snapshot = snapshot
        self.now = now
        self.sessions = {}
        self.lock = Lock()
        self.slots = BoundedSemaphore(MAX_HANDLERS)
        self.request_seconds = request_seconds
        self.active = {}
        self.active_lock = Lock()
        self.closing = False
        # Deliberately not configurable beyond the port. No proxy trust.
        super().__init__(("127.0.0.1", port), PrivateHandler)
        self.authority = "127.0.0.1:" + str(self.server_port)

    @contextmanager
    def state(self, deadline):
        remaining = deadline - monotonic()
        if remaining <= 0 or not self.lock.acquire(timeout=remaining):
            raise TimeoutError("Request deadline")
        try:
            if monotonic() >= deadline or self.closing:
                raise TimeoutError("Request deadline or service shutdown")
            yield
        finally:
            self.lock.release()

    def start_session(self, request, deadline):
        with self.state(deadline):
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

    def existing(self, token, version, deadline, request=None, end=False):
        # Serialize one local snapshot operation at a time to bound CPU and work.
        with self.state(deadline):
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
        with self.active_lock:
            admitted = not self.closing and self.slots.acquire(blocking=False)
            if admitted:
                self.active[request] = monotonic() + self.request_seconds
        if not admitted:
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.release(request)
            raise

    def deadline(self, request):
        with self.active_lock:
            return self.active[request]

    def release(self, request):
        with self.active_lock:
            self.active.pop(request)
            self.slots.release()

    def process_request_thread(self, request, client_address):
        # Per-operation socket timeout alone is not an end-to-end bound. Shut
        # down the descriptor at the absolute deadline so reads/writes unblock.
        timer = Timer(max(0, self.deadline(request) - monotonic()), stop_io, (request,))
        try:
            timer.start()
            super().process_request_thread(request, client_address)
        except BaseException:
            self.shutdown_request(request)
            raise
        finally:
            timer.cancel()
            if timer.ident is not None:
                timer.join()
            self.release(request)

    def server_close(self):
        with self.active_lock:
            self.closing = True
            sockets = tuple(self.active)
        for request in sockets:
            stop_io(request)
        # ThreadingMixIn joins non-daemon handlers after their I/O is released.
        super().server_close()

    def handle_error(self, request, client_address):
        # Deliberately do not log inputs, headers or client-specific tracebacks.
        pass


class PrivateHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "GitBall"
    sys_version = ""
    timeout = REQUEST_SECONDS

    def setup(self):
        super().setup()
        self.deadline = self.server.deadline(self.request)
        self.rfile = HeaderReader(self.rfile)

    def handle_one_request(self):
        try:
            super().handle_one_request()
        except HeaderLimit:
            # A long request line can fail before BaseHTTPRequestHandler has
            # initialized its status-line state. Don't include the raw line.
            self.request_version = self.protocol_version
            self.requestline = ""
            self.command = None
            self.respond(431)

    def log_message(self, fmt, *args):
        pass

    def handle_expect_100(self):
        self.respond(417)
        return False

    def respond(self, code, body=None, **headers):
        self.close_connection = True
        if monotonic() >= self.deadline:
            return
        data = (json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                if body is not None else b"")
        if len(data) > MAX_RESPONSE:
            code, data, headers = 503, b"", {}
        if monotonic() >= self.deadline:
            return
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
            code, _ = self.server.existing(*pair, self.deadline, end=True)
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
            token, response = self.server.start_session(req, self.deadline)
            if token:
                self.respond(200, response, Mcp_Session_Id=token)
            elif response:
                self.respond(400, response)
            else:
                self.respond(503)
            return
        pair = self.session_values()
        if pair is not None:
            code, response = self.server.existing(*pair, self.deadline, request=req)
            self.respond(code, response)


def serve_cli(server):
    """Stop admission on terminal interrupt or external SIGTERM, then close I/O."""
    stopped = False

    def stop(*_):
        nonlocal stopped
        stopped = True

    signals = (signal.SIGINT, signal.SIGTERM)
    before = {sig: signal.signal(sig, stop) for sig in signals}
    server.timeout = 0.2
    try:
        print(f"GitBall listening on http://{server.authority}/mcp (private loopback only)",
              file=sys.stderr, flush=True)
        while not stopped:
            server.handle_request()
    finally:
        # Keep signal handling installed while aborting open I/O and joining.
        server.server_close()
        for sig, handler in before.items():
            signal.signal(sig, handler)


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
            serve_cli(server)
    except OSError:
        parser.exit(2, "Could not bind the requested loopback port. Check it locally.\n")


if __name__ == "__main__":
    main()
