# Discord adapter: offline preview

The `/gitball ask:<question>` preview reuses GitBall's local football gateway.
It accepts only explicit application-command fixtures. It does not subscribe
to Discord messages, send alerts, register an application, or call Discord.
Replies use Discord's ephemeral response format and suppress mention
notifications. The fixture is proof of the gateway-to-response mapping, not
a working web endpoint or bot.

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
