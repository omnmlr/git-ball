# Telegram: optional shared football gateway

The existing `telegram_bot.py --data ...` snapshot route is unchanged.
Operators can opt in to the same deterministic sports gateway used by other
adapters, including configured fixture provenance, snapshot freshness checks
and local usage quotas. The gateway does not require AI or a sports API key.

## Try it without a bot account

From the repository root, run:

```sh
python3 -m adapters.telegram.rehearsal
```

The fake Bot API feeds the real adapter a synthetic match query, ambient group
chat, an unlisted chat and a stale command. Only the addressed query attempts
a reply, in the original topic. An ambiguous send is not repeated during this
polling session. It uses temporary local state only: no token, provider request
or real delivery. A process restart's delivery guarantees are not exercised.

## Authorized pilot

On a privately authorized pilot host, start with [examples/gateway.json](../../examples/gateway.json)
as a template. Store the copy and its quota database outside the repository,
set `synthetic_demo` to `false`, use absolute `data` and `quota_db` paths, and configure
the local `GITBALL_QUOTA_KEY` secret (at least 32 random bytes in a text-safe
encoding). Supply the authorized bot's `GITBALL_TELEGRAM_TOKEN` through your
local environment or secret manager. Never commit or send either secret in
a chat message.

Check that the local file and gateway inputs work before connecting. No bot
token is needed for this check; it does not verify chat access or create a
quota database or reply journal.

```sh
python3 telegram_bot.py --preflight --gateway-config /absolute/private/gateway.json \
  --allow-chat YOUR_APPROVED_NUMERIC_CHAT_ID
```

Then run the authorized bot:

```sh
python3 telegram_bot.py --gateway-config /absolute/private/gateway.json \
  --allow-chat YOUR_APPROVED_NUMERIC_CHAT_ID
```

Repeat `--allow-chat` only for consenting selected chats. Keep the bot's group
privacy settings enabled. Unlisted chats, ambient group messages, anonymous
senders and stale updates are ignored before the gateway runs. In groups,
use `/gitball@YourBotUsername` or reply directly to the bot. Recognized topic
replies preserve the topic ID; unsupported or invalid topic metadata cannot
fall back to the main chat. Chat and sender IDs are namespaced before shared
quota accounting, and the gateway stores keyed quota counters rather than IDs
or raw messages. For per-installation isolation, use a dedicated quota DB and
secret; sharing the DB also shares its global quota across processes.

This mode adds no alerts, subscriptions, AI inference or private-message
history. It does not collect quoted-message contents. Out-of-quota requests
are silent, and a send with an unknown outcome is not automatically repeated.
Loopback tests use a fake Bot API and the actual Python gateway; they do not
establish live Telegram behavior. Check the official [Bot API](https://core.telegram.org/bots/api)
and qualify one authorized chat before broader use.

### Optional restart duplicate suppression

Add `--reply-journal /absolute/private/telegram-replies.sqlite` to either
adapter mode. Use an owned directory with mode `0700`, outside the repository,
and one dedicated journal per bot. This opt-in records only hashed bot/update
identifiers and local expiry times. It does not save the token, chat, topic,
message, response, or provider acknowledgement offset. Keep the same journal
when restarting; without it, duplicate suppression is in-session only.

Claims are written before the handler and send attempt and expire after the
existing 120-second message freshness window. A restart that receives a
still-fresh already-claimed update skips it. This provides local at-most-once
attempts, **not** exactly-once delivery: a crash before send can lose the reply,
and ambiguous sends are never retried. Starting with a new journal loses prior
claims. Telegram's poll offset still starts fresh rather than acknowledging
updates from an old persisted offset. Use a single poller per bot. The adapter
stops if the journal is unavailable, invalid, bound to a different bot, full,
or its local clock moves backwards. Restart only after the operator resolves
the underlying condition; don't clear a working journal to force a retry.

This is restart-only suppression, not Telegram offset recovery for an
uninterrupted poller. Telegram may randomize the next update ID after a week
without new updates. The existing in-memory poll offset does not detect that
reset and can skip a newly issued lower ID. The local expiry/reuse test starts a
fresh poller at offset zero; it does not qualify that continuously running case.
