# GitBall release-candidate checklist

**Local checkpoint, not a launch:** `8fffaa2ce2d90f5718b0916559a6c1ca4541a463` on December 18, 2026. [GitHub Verify passed for that commit](https://github.com/omnmlr/git-ball/actions/runs/50212709091). Pin the exact revision you intend to run and repeat the checks below if the revision changes. This checklist does not clear a provider, account, host, or target launch date.

## 1. Verify the free local path

From a clean, trusted checkout on Linux or macOS, with Python 3.10+, Node.js 20+ and system IANA time zones already installed:

```sh
python3 scripts/offline-release-check.py
python3 deploy/stage-sports.py
python3 -m unittest discover -s tests -p test_alert_rollback.py -v
```

No purchases, accounts, keys, external providers or Docker daemon are needed. These commands use disposable local state. The [release check](OFFLINE-RELEASE-CHECK.md) exercises addressed sports replies, quiet groups, fixture delivery and recovery, local MCP and SVG rendering. The sports staging check tests the image's file layout, not a Docker build; the image does not package the messaging adapters or MCP. The full rehearsal has not been qualified on Windows.

If an authorized local copy of the OpenFootball 2025–26 season is already available, use it instead of a demo to verify one archived result:

```sh
python3 gitball.py --data ./en.1.json --source 'OpenFootball 2025–26 Premier League' --ask 'Results on 2025-08-15'
```

Expect Liverpool 4–2 Bournemouth, marked as historical. Follow [local MCP installation](../INSTALL.md#connect-a-local-mcp-client) and verify an actual `find_results` invocation with the same source and score, not an assistant's recollection. No model inference is required. The browser rehearsal checks results and standings at 320 and 390 px, in both themes, using synthetic data, the real MCP SDK and sandboxed Chromium. It is not a named consumer-app or physical-device test.

## 2. Know what can be shown now

| Surface | Safe claim at this checkpoint |
| --- | --- |
| Sports and alerts | Deterministic local fixtures, archived results, standings and analysis without AI. Test poller/outbox follows, score transitions, corrections and restart receipts are offline; a simulated receipt is not WhatsApp delivery or a live VAR feed. |
| Graphics | [Relay assets](../design/brand/README.md) and [design masters](../DESIGN.md) are editable. [Archived full-time](EDITORIAL-ARCHIVE-CARD.md), [goal replay](EDITORIAL-GOAL-CARD.md) and [starting XI](EDITORIAL-LINEUP.md) editorial output are opt-in local commands; see [local design and rehearsal examples](../design/previews). These examples and any separate reference-recreation study are design candidates, not owner-approved launch artwork. A new study does not approve earlier graphics or authorize launch. Demo scores and lineups are fictional, not provider coverage. No platform recompression or delivery is qualified. |
| Preferences | [Portable favorites](../preferences/README.md#opt-in-favorites-in-a-private-whatsapp-chat) export only team names; explicit restore requires an empty verified private chat and matching teams. No account linking, subscription/AI-settings migration or group sharing. Keep local state, keys and backups private. |

A permitted archive is not permission to redistribute every field or artwork. Check rights and required attribution before sharing cards. The [live-feed research](../research/LIVE-FOOTBALL-FEEDS.md) leaves SportScore permissions and live performance unresolved. [OpenLigaDB](../research/OPENLIGADB-POLLING.md) is a narrow community-curated snapshot pilot, not a timing guarantee. For any future public live claim, qualify source terms and the exact competition, feature and output channel; record event/reference time, first observation, delivery and missing cases across representative matches.

## 3. Keep launch gates closed until approved

- **WhatsApp:** Do not pair or start live mode without explicit owner authorization for launch or a private pilot, a dedicated operator-owned line, exact allowlisted chats and consent. Use the [experimental Baileys runbook](../adapters/whatsapp/README.md#whatsapp-pilot-experimental), private files and one session process; run preflight before the privately handled QR step. Verify a DM, an addressed group reply, group silence and clean shutdown. Never share the QR or credentials. The adapter does not send outbox alerts.
- **Named consumer apps:** No public MCP origin exists at this checkpoint. Never give a user the repository URL or [private loopback endpoint](PRIVATE-MCP-HTTP.md) as a public connector. For ChatGPT, Claude, Grok and Gemini separately, confirm account eligibility and current official setup. Only after authorized public HTTPS is available, verify an actual harmless historical tool call, source/status labels and text fallback, then verify the rendered card, pagination and accessibility in that exact named app and account. Record client/version/device and what failed or was unsupported.
- **Rollback:** Follow the [pause-and-restore runbook](../deploy/README.md#pause-and-rollback-rehearsal). Stop external senders, timers and automatic restart first. Preserve current consent, regard unknown external sends as ambiguous, and never retry them blindly. Back up quiesced SQLite state, restore only in isolated staging and check leases/expiry before return to service. Real account restore and external exactly-once delivery are unverified.

Keep public signup, hosted credential entry and paid inference off unless separately approved and qualified.
