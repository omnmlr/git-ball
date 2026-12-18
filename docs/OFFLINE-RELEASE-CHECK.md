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

## Core messaging: private ask/reply qualification

Run these smaller checks from the repository root if you only need messaging
evidence. The common prerequisites are Python 3.10+, Node.js 22.16+ (for
Discord's built-in SQLite), and system IANA time zones. On main at `ddbb2ae` or later,
run `node scripts/check-messaging-core.mjs` for one combined check. It requires the same sourced
synthetic result in five replies across the three adapters, starts no provider
connection or socket, and cannot establish live delivery. The individual
checks below give more targeted evidence.

```sh
node --test adapters/whatsapp/core.test.mjs
python3 -m adapters.telegram.rehearsal
python3 -m unittest discover -s tests -p test_telegram.py -q
node adapters/discord/signed-fixture.mjs
node --test adapters/discord/signed-interaction.test.mjs
```

At `e77033cea0d9314a661c4339ee09bc5731f87f45`, the WhatsApp suite passed
15 tests; Telegram passed 11 plus a one-attempt rehearsal with the original
topic preserved and no retry on an ambiguous send; Discord passed 8 and the
synthetic signed fixture returned PONG, an ephemeral answer with mentions
disabled, and a duplicate rejection. WhatsApp and Telegram use fake events;
Discord's tests use synthetic signatures and a local loopback check. No
platform account, real message, or public listener is involved.

For the adapter you plan to qualify, use its own private non-demo gateway
configuration (`"synthetic_demo": false`) and separate quota database. The
[WhatsApp](../adapters/whatsapp/README.md), [Telegram](../adapters/telegram/README.md#authorized-pilot)
and [Discord](../adapters/discord/README.md#operator-only-local-http-ingress)
guides specify the files and permissions. From the repository root:

```sh
node adapters/whatsapp/run.mjs --preflight --config /absolute/private/wa-gateway.json \
  --session /absolute/private/wa-session --allow-chat YOUR_TEST_CHAT_JID
python3 telegram_bot.py --preflight --gateway-config /absolute/private/tg-gateway.json \
  --allow-chat YOUR_APPROVED_NUMERIC_CHAT_ID
node adapters/discord/private-ingress.mjs --preflight /absolute/private/discord.json
```

Replace placeholders privately. WhatsApp and Telegram need their local quota
key even at preflight; Discord's preflight does not. None needs a platform
token, pairing, a public listener, or a real message.

**Stop here unless the owner explicitly authorizes the specific platform and
the exact consenting test destinations.** For a permitted first real check,
use an authorized archived snapshot with an independently known answer. Send
only one deliberate question per tested context. Confirm that the result says
it's a snapshot, ambient group chatter stays unanswered, and no reply appears
outside the allowed destination. Stop on unexpected routing or an uncertain
send; do not retry that send blindly.

| Platform | What the owner still needs to approve or supply | First genuine evidence to record |
| --- | --- | --- |
| [WhatsApp](../adapters/whatsapp/README.md) | Operator-owned dedicated line, private pairing, exact allowlist, and test-chat consent. Run the no-network preflight first. The experimental unofficial Baileys adapter is not a platform compatibility promise. Never share the QR or session files. | One direct-message answer and one reply to a real bot mention in a consenting group; unrelated group chatter stays silent; session stops cleanly. |
| [Telegram](../adapters/telegram/README.md#authorized-pilot) | Authorized bot token provisioned privately by its owner and explicitly approved chat IDs. Run the tokenless gateway preflight first; preserve group privacy settings and use one poller. | One private answer; in an approved group, one addressed command or direct reply to the bot. If testing a topic, confirm the answer stays there. |
| [Discord](../adapters/discord/README.md#operator-only-local-http-ingress) | Owner authorization for a real application, guild command registration and exact consenting guild/channel, plus a verified HTTPS route for Discord itself. Do not expose the local rehearsal to obtain that route. | Actual Discord validation PING and one guild slash command that receives a private, mention-suppressed answer within the platform's response deadline. Do not claim DM support from this check. |

Record the tested revision, platform and pass/fail without keeping tokens, raw
messages, chat IDs, or QR output. An offline pass or local preflight is not
evidence of genuine delivery, broader qualification, or launch approval.

## Staging gates still required

- Qualify a timely, permitted event source on an actual match before offering
  live scores, VAR or goal notifications. Record event, observation, and
  delivery times separately. The synthetic restart receipt is not a claim of
  exactly-once external delivery.
- Qualify a public origin only on separately approved infrastructure. For any
  hosted assistant, test the connector and the rendered component independently.
  The [loopback transport](PRIVATE-MCP-HTTP.md) is not a public reverse-proxy recipe.
- Keep paid inference, hosted credential entry, and public signup off until
  separately authorized and qualified. No deployment is performed by this check.
