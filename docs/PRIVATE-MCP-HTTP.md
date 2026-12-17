# Private Streamable HTTP pilot

Use this option only when a trusted client on the **same machine** needs HTTP instead of [stdio](../INSTALL.md#connect-a-local-mcp-client). On a computer where other users or untrusted processes can access localhost, prefer stdio. There is no authentication for local peers and no hosted GitBall connector.

Use Python 3.10+ and an explicitly chosen public historical file, such as the [OpenFootball sample](../INSTALL.md#local-free-no-sign-in):

```sh
python3 gitball_mcp_http.py --data /absolute/path/en.1.json \
  --source 'OpenFootball 2025–26 Premier League' --port 8768
```

Set the client connection to **Streamable HTTP** at `http://127.0.0.1:8768/mcp`. Use the literal IPv4 loopback address rather than a hostname. Don't set a key or enter a password. Stop the terminal process when done and restart after replacing the snapshot. Do not tunnel, publish, bind another interface or expose the URL through a reverse proxy. TLS is not used for this private same-machine rehearsal. A separate public deployment design must cover HTTPS, access controls, request limits, Origin policy, logging, source redistribution rights, and provider/client qualification before any public exposure.

The worker bounds each accepted connection from admission: a five-second
absolute I/O and state-lock deadline, 16 KiB for the request line and headers
combined, 64 KiB for the body, 256 KiB maximum transmitted JSON response, and
a cap of eight active handlers with bounded queues. It retains at most 32
sessions, with ten-minute inactivity expiry and no server-side event stream.
An expired or surplus connection may close without an HTTP reply; start a
fresh connection as appropriate. Press Ctrl+C or send SIGTERM to stop
accepting, interrupt active socket I/O, and join the bounded handlers.
The deadline is not an OS process quota or a guarantee about CPU scheduling.

It accepts the exact loopback Host and rejects requests with Origin headers;
it does not enable browser CORS or honor forwarded headers. It logs no
request bodies or session IDs. These are local boundaries, not a production
traffic or resource-consumption claim.

The official MCP JavaScript SDK 1.32.2 connected, listed tools, retrieved Liverpool's 4–2 recorded result against Bournemouth, computed a table from 380 recorded matches, and ended the session over the real HTTP transport. OpenCode v2.5.1 reported the loopback connector connected using `mcp.servers.gitball` with `type: remote`, `url: http://127.0.0.1:8768/mcp`, `oauth: false` and `protocol: legacy`. That qualifies native discovery, not model inference or a consumer app. The test suite independently covers lifetime, request policy and socket lifecycle.

A hosted chat cannot use this address on your machine. Do not paste it into ChatGPT, Claude or Grok connector settings. See the [hosted app status](../INSTALL.md#hosted-chat-apps-endpoint-not-available-yet).
