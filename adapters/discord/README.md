# Discord adapter: offline preview

The `/gitball ask:<question>` preview reuses GitBall's local football gateway.
It accepts only explicit application-command fixtures. It does not subscribe
to Discord messages, send alerts, register an application, or call Discord.
Replies use Discord's ephemeral response format and suppress mention
notifications. The fixture is proof of the gateway-to-response mapping, not a registered bot.
A separate local HTTP ingress is available for controlled qualification.

From the GitBall checkout with Python 3.10+:

```sh
python3 -m adapters.discord.fixture --config examples/gateway.json \
  --now 2025-08-16T18:30:00+01:00 --allow-channel 1001 \
  < adapters/discord/fixture.guild.json
```

The result includes a scheduled Arsenal fixture and a finished result from
the **synthetic snapshot**. Remove the allowlist flag to see `null`. An offline
direct-message fixture needs `--allow-direct` and a top-level `user.id`; a guild
fixture needs an allowed `channel_id` and `member.user.id`. The CLI requires a
fixture-only config and uses an automatically removed quota database. Do not
paste real interaction payloads, tokens, or personal data into fixtures or Git.

[command.json](command.json) is a registration **template**, not registered.
For a future authorized pilot, register it as a guild command in a consenting
test guild first, and use Discord's
[application command guidance](https://docs.discord.com/developers/interactions/application-commands).
Separately qualify DMs before advertising them.

## Remaining live transport work

A live transport must validate the request identity, application and intended
destination before trusting invocation fields. For an HTTP integration, use
Discord's [request verification and response requirements](https://docs.discord.com/developers/interactions/receiving-and-responding):
verify the signature over the unmodified request bytes, implement the required
PING response, reject stale or repeated invocations, and acknowledge or defer
within three seconds. Then send the ephemeral result through the supported
response path. The fixture's ignored `null` must **not** be returned as a live
callback; the live transport needs a valid private denial or quota response
for recognized commands. Retry and deduplication belong to the live transport,
not the synthetic fixture. Do not log raw requests or response tokens, and
don't enable ambient message intents. No live account, transport, or Discord
permission has been provisioned or tested.

## Signed interaction rehearsal

Node.js 22.16+ and Python 3.10+ can run the local signed-interaction
harness (Node's built-in SQLite may display an experimental notice):

```sh
node adapters/discord/signed-fixture.mjs
node --test adapters/discord/signed-interaction.test.mjs
```

The harness generates a throwaway Ed25519 keypair and invokes a request
handler **without any network listener or Discord connection**. It verifies
the signature over the unmodified timestamp followed by raw request bytes,
then checks the application ID, supported version, and exact guild/channel
consent. A synthetic PING yields a PONG; an authorized guild command invokes
the same local Python snapshot gateway and returns a private,
mention-suppressed response. No real Discord tokens or keys are needed or
printed. The handler exposes response status and body for an eventual
transport to serialize; it never posts anything.

A bounded SQLite replay journal keeps signed interaction IDs until their
acceptance window expires, across restarts. It rejects duplicates, excess
state, unavailable stores and a backwards clock without invoking the
gateway. The journal holds identifiers and expiration times only; use a
dedicated protected local file. There is no claim of exactly-once network
delivery. The signature window is intentionally conservative for this preview.
The signed command accepts only explicitly opted-in guild/channel pairs;
signed DMs are not wired in this rehearsal.

Before enabling a live HTTPS endpoint, connect this layer to an ingress that
captures the original bounded bytes, rejects duplicated signature headers
and passes the raw `X-Signature-Timestamp` and `X-Signature-Ed25519` values
without rewriting them. Use the real application's authorized public key and
identity. Never expose this rehearsal or trust fixture-generated keys in a
live process. In a consenting test guild, verify published Discord payload
and validation-PING shapes, admission control, acknowledgement within
Discord's three-second deadline, explicit failure responses, and a real
command. For potentially slow work a real transport must defer within the
deadline and complete through the authorized interaction response path.
The local ingress below qualifies only its local receipt-to-response budget.

## Operator-only local HTTP ingress

`node adapters/discord/private-ingress.mjs /absolute/private/discord.json`
binds only to `127.0.0.1` and accepts POST at `/interactions`. No Discord
API call, app registration, public bind, outgoing reply token, or automatic
deferred callback is implemented. Keep the JSON at mode `0600` with these
fields:

- `applicationId` and `publicKeyHex`: the authorized app identity and
  Ed25519 **public** verification key.
- `guildChannels`: exact consenting guild/channel ID string pairs.
- `journal`: absolute private path to a local SQLite replay file.
- `gatewayConfig`: absolute path to an owned mode-`0600` gateway JSON
  with `"synthetic_demo": false` and a dedicated local quota DB.
- Optional `port`: loopback port, default 8788.

Before serving, run
`node adapters/discord/private-ingress.mjs --preflight /absolute/private/discord.json`.
This checks config, app/channel syntax, private state paths and the local
Python snapshot without a quota key, listener, database creation or live
Discord signature check. It does not approve or test a Discord account.

Put the state paths in owned mode-`0700` directories and set the local
`GITBALL_QUOTA_KEY` privately in the process environment. No Discord bot
token belongs in these files. The ingress authenticates exact raw bytes,
restricts requests and responses, and at most runs one local deterministic
Python answer at once. Slow local answer attempts are terminated and return
a private fallback when possible; overloaded or transport-deadline requests
fail closed. These local limits do not prove Discord received the answer in
three seconds.

A future **separately authorized** private-guild test still requires a real
Discord app and guild command registration, plus a verified external HTTPS
route to this exact local path that forwards the raw request and signed
headers without logging their contents. Validate Discord’s real PING,
ephemeral response, and deadline in a consenting test channel before
advertising platform support. Do not expose the local ingress publicly for
this rehearsal.
