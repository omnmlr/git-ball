# Repeatable offline release check

Run from a clean Linux or macOS checkout with Python 3.10+, the system IANA
time-zone database, and Node.js 20+. The WhatsApp preflight uses POSIX file
permissions; this full rehearsal is not qualified on Windows:

```sh
python3 scripts/offline-release-check.py
python3 -m unittest discover -s tests -q
node --test adapters/whatsapp/core.test.mjs
(cd analytics && python3 -m unittest -q)
```

The first command passes synthetic data through the shipped entry points:
fixture and table replies, silence for an unaddressed group, a private Discord
response fixture, a fake Telegram topic reply with an ambiguous send and no
retry within the polling session, the no-network WhatsApp preflight, MCP discovery and a scored
result, the SVG renderer, and ordered goal/correction/full-time receipts
recovered by separate processes on the same temporary database. It uses a fresh
scratch directory and no accounts or real credentials. The WhatsApp preflight
must not create session state. No network or public service is started.

Treat the output as evidence for the checked-out commit, not permission to
launch. It does not verify live scores, actual message delivery, customer
accounts, public HTTPS, tool invocation on consumer assistants, or mobile
rendering on a physical phone. The [installation guide](../INSTALL.md) has the
separate historical source and sandboxed MCP card checks.

## Staging gates still required

- Qualify a timely, permitted event source on an actual match before offering
  live scores, VAR or goal notifications. Record event, observation, and
  delivery times separately. The synthetic restart receipt is not a claim of
  exactly-once external delivery.
- With the operator's dedicated test number, private terminal, verified chat
  allowlist and test-chat consent, follow the
  [WhatsApp preflight and pairing guide](../adapters/whatsapp/README.md).
  Verify one DM, one deliberately addressed group reply, group silence and
  clean shutdown. Do not share the QR or auth files. Baileys is experimental.
- Qualify a public origin only on separately approved infrastructure. For any
  hosted assistant, test the connector and the rendered component independently.
  The [loopback transport](PRIVATE-MCP-HTTP.md) is not a public reverse-proxy recipe.
- Keep paid inference, hosted credential entry, and public signup off until
  separately authorized and qualified. No deployment is performed by this check.
