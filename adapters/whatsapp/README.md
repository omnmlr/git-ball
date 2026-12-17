# WhatsApp pilot (experimental)

This adapter uses the unofficial [Baileys](https://github.com/WhiskeySockets/Baileys) client, pinned to the stable 7.2.3 release at development time. It is not WhatsApp's official API. Compatibility and account continuity are not guaranteed. Do not link a personal account, run a public service, or attempt to evade platform enforcement. Run only with the owner's explicit permission and the consent of test-group admins and participants. Check upstream releases and advisories again before running.

Prerequisites: Node.js 20+, Python 3 with the GitBall gateway configured, a POSIX machine with an operator-owned private directory outside the checkout, and exact authorized test-chat JIDs. Install from this folder with `npm ci --ignore-scripts`; if an audited dependency requires a setup step, inspect it instead of blindly enabling install scripts. No network activity is necessary to run `npm test`. Do not commit credentials, auth files, or chat identifiers.

Before any linking, copy `examples/gateway.json` to an operator-owned
config outside the checkout (mode 0600). Set `synthetic_demo` to false,
set absolute `data` and `quota_db` paths, and keep quota/alert databases
outside the checkout and the private WhatsApp session. Set a dedicated
`GITBALL_QUOTA_KEY` of at least 32 random bytes through your private runtime
environment, not in the config, command, Git repository, or chat.

Run this check with the same paths and intended allowlist as the live pilot:

```sh
node run.mjs --preflight --config /absolute/private/gateway.json \
  --session /absolute/private/gitball-wa-session --allow-chat YOUR_TEST_CHAT_JID
```

Preflight checks local paths, permissions, the configuration, and the presence
of the quota key without importing Baileys, reading auth contents, touching
the network, creating state, or pairing. It doesn't validate an account or
verify delivery. A not-yet-existing session directory can pass.

After separate authorization:

```sh
node run.mjs --live --config /absolute/private/gateway.json \
  --session /absolute/private/gitball-wa-session --allow-chat YOUR_TEST_CHAT_JID
```

Initial authorized linking requires the additional `--pair` flag and a private physical terminal. A pairing QR is a temporary credential. Never share it or record terminal output. Remove the flag after linking. Keep the session on a private optionally disk-encrypted volume; files are locally permission-restricted, not separately encrypted. Run exactly one process per session. A crash can leave an empty `.gitball-session-lock` directory; remove it manually only after verifying there is no live process. Unlink the device through WhatsApp if no longer in use.

Direct chats can ask naturally. In a group, only bot mentions or replies to an outbound message this process remembers are handled. Reply-only addressing forgets earlier outputs after restart. Ignore history, own messages, unauthorized chats and stale events. No message archive is kept, and this adapter does not read group roster/admin data or send alerts. Group admin privileges are not inferred or passed to the gateway. A recoverable connection failure is retried with capped backoff; logout, replacement, or unknown close reasons stop the session rather than attempting relink.

An in-flight send is not replayed after a disconnect or an unconfirmed send.
The adapter stops on a send deadline or an unconfirmed provider rejection
rather than automatically duplicating a reply. Stop signals cancel local
gateway work and reconnect delay, then wait briefly for Baileys to report
terminal destruction and its WebSocket to close. A resolved end request by
itself does not release the lock or permit a reconnect.
If closure or credential writes cannot be confirmed, the lock stays in
place for operator inspection. None of these bounds prove message
delivery or cancel a send the provider may already have accepted.
Authorization to connect is separate from installation and testing.

Optional [private favorites](../../preferences/README.md#opt-in-favorites-in-a-private-whatsapp-chat)
can be enabled by the operator for addressed DMs only. They are off by default.


Run `npm test` for offline boundary and Python subprocess tests. Pinned package import and required exports were verified without opening a connection. Live protocol compatibility and end-to-end behavior in a consenting group still require separate qualification.

## Follow a scheduled match

With a local alert outbox and the deployment's OpenLigaDB round snapshot configured
under `bundesliga_cache`, try “follow Bayern München” or “follow Bayern München vs
Dortmund”. GitBall only offers upcoming exact-name matches from the recent
OpenLigaDB snapshot. It does not infer an alias or auto-subscribe by name. Reply
with an explicit code, for example “follow #42”. Try `/follows` to see this chat's
followed codes or “unfollow #42” to remove one; removal still works offline.

In an addressed group, only explicitly configured `alert_admins` can list,
add or remove the group's follows. Direct chat follows are separate. A missing,
stale, conflicting or wrong-provider snapshot blocks new follows. “Follow” means
opt in to the local outbox pilot; Baileys does not send those alerts yet.

## Offline subscription and notification rehearsal

The following test invokes the real local chat gateway and the separate **offline-only**
dispatch CLI in clean subprocesses. It never imports Baileys, contacts a provider, or sends a message:

```sh
python3 -m unittest discover -s tests -p 'test_whatsapp_alert_replay.py' -v
```

It covers silent handling of unaddressed group commands, administrator opt-in,
one watched match shared across subscriptions, duplicate observations, a
score correction, stale notice expiry, cross-transport isolation and a crash
after delivery but before acknowledgment. It also runs the real round poller with
injected responses: a name lookup against its persisted cache is read-only, a
configured group admin confirms the displayed match code, and a later verified
final is queued and survives a simulated interruption between sink receipt and
acknowledgment. Only the explicitly allowlisted synthetic group is replayed.
Use a fresh private fixture directory
for both databases. If preparing your own synthetic outbox, invoke:

```sh
python3 adapters/whatsapp/replay_alerts.py --offline-replay \
  --outbox /private/fixtures/alerts.db --sink /private/fixtures/delivered.db \
  --allow-fixture wa:fixture-group --now 74
```

The clock and recipients are synthetic. The sink is paired with that outbox,
and models deduplication by durable notice ID. In the demo, a 60-second lease
allows restart recovery and a 15-minute age bound prevents stale deliveries.
The command never accepts real chat IDs and only leases and prunes explicitly
allowlisted WhatsApp fixture rows without a topic.

This proves fixture behavior, not exactly-once WhatsApp delivery. The current
pilot does not send alerts over Baileys. A live rollout still needs dedicated
pairing, group consent, independent validation of send acknowledgments and
ambiguous retries, and a qualified event source. The queue emits score updates
and confirmed corrections; it does not infer a goal scorer, assist, VAR,
fulltime, or another event from a score alone.
