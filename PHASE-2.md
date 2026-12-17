# Phase 2: WhatsApp pilot checkpoint

| Capability | Evidence and boundary |
| --- | --- |
| WhatsApp | Baileys 7.2.3 adapter and a bounded Python gateway. Pinned npm package imports and required exports verified without creating a socket. Offline Node routing and subprocess tests. Exact chat allowlist, addressed groups only, small retained IDs for in-process dedup and known bot replies, no ambient chat archive. Session files survive a clean restart; real linking, platform compatibility and restart recovery are not qualified. |
| Sports source | OpenLigaDB current Bundesliga fetch and separate historic OpenFootball feed. One bounded shared snapshot with age in the data; explicit stale/missing handling. Official read on Dec 17 returned nine scheduled fixtures and no in-play evidence. Do not label past kickoff as live. Outages occurred on repeated HTTPS attempts. |
| True in-play status | Opt-in football-data.org V4 command recognizes explicit IN_PLAY and PAUSED. Tests normalize sample responses; no authenticated live request or coverage/latency qualification. Verify the specific plan and permissions before public use. |
| Notifications | Local SQLite subscriptions, one observation per watched match, ordered leases, deduplication and explicit correction tests. The OpenLigaDB poller will not infer goals, VAR, or a revision timestamp. WhatsApp automatic deliveries are not connected; team/competition subscriptions, cards and lifecycle events remain pending. |
| Chat experience | Match lists and source footers, configurable GitHub/home links, regional match-oriented HTTPS viewing registry, and dated full-time score checks for explicitly quoted claims. Registry ships empty and needs operator-reviewed entries. Example black/purple SVG, not sent over WhatsApp. |
| AI | Optional evidence selection module with local Ollama or free OpenRouter route. Tests verify opt-in, quota and evidence-only rendering. No authorized model inference tested, no live chat AI route. [OpenRouter limits](https://openrouter.ai/pricing), [Groq limits](https://console.groq.com/docs/rate-limits), [Cloudflare Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/). |
| Hosting | Synthetic Linux benchmark processes 48 gateway requests across six simulated groups in four subprocess slots. Early run ~36 ms median and ~48 ms p95; largest child ~30 MiB. Not Baileys RSS, sustained capacity, internet latency or a hosting recommendation by itself. AWS readiness notes in [operations](research/OPERATIONS.md); no services activated. |

### Zero-credential walkthrough

```sh
python3 -m unittest discover -s tests -v
node --test adapters/whatsapp/core.test.mjs
python3 analytics/gateway_latency.py
python3 sports_poll.py --cache /tmp/gitball-bundesliga.json
```

Set `bundesliga_cache` to the absolute path of that file in a private copy of `examples/gateway.json`. Then ask `/bundesliga`. Schedule at most once per minute in a single operator-owned polling process; a failed fetch must not refresh the cache's timestamp. A historical source is not a fallback for live claims.

The gateway is a trusted local subprocess, not a web endpoint: only authenticated adapters may supply chat/sender context. For real chats remove `synthetic_demo`, use absolute data and database paths outside the checkout, and set a local random `GITBALL_QUOTA_KEY` of at least 32 bytes. The rate-limit database holds pseudonymous counters, not message bodies. Optional alert state holds authorized destination identifiers; keep it private. If enabling local group subscriptions, set `alert_admins` per group only after verifying delegated owners out of band; the adapter does not yet fetch platform admin roles. Do not promise delivery while only the alert outbox is configured.

Use `/watch <fixture-id> NG` after adding a verified fixture and country entry to [the registry](examples/VIEWING-REGISTRY.md). For `/factcheck` with a quote, the accepted form is `YYYY-MM-DD Home 2–1 Away` using exact names from the source. Unsupported claims do not go to an AI provider.

### What the pilot owner must provide

A separate test number you control; one consenting test group (or one consenting DM participant); the exact test chat identifiers supplied locally, not posted in GitHub; and a private POSIX terminal where you can scan the linked-device QR from the WhatsApp app. Review the pinned package and install requirements before pairing. Use the [adapter guide](adapters/whatsapp/README.md). Keep the QR and sessions private. Do not substitute a personal number or production community to get around this requirement. The first live sports status test needs an authorized provider token or a currently active fixture from a source with explicit status; do not assume the free plan is real-time.

WhatsApp is preferred for the pilot, but not guaranteed by the platform. The existing Telegram adapter and local query tools are independent of it. Discord, live transport alert dispatch and general research aren’t ready for this checkpoint.
