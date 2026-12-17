# Offline alert outbox health

Use on the operator's private machine with Python and SQLite 3.25+:

```sh
python3 -m alert_outbox_health /private/gitball/alerts.db --platform whatsapp --max-age 900
```

The command opens an existing database read-only and prints aggregate JSON.
Without a platform filter it aggregates all platforms, including fixture
transports. It doesn't open a network connection, enqueue, claim, retry,
acknowledge, or delete notices, or expose chat IDs, match IDs, scores,
receipts, database paths or message bodies. It sees committed WAL data;
don't rely on inspecting an isolated database file copied without its WAL.
No output implies live delivery success or failure.

States are exclusive, in this precedence: active lease, missing age,
future-dated evidence, expired by configured age, behind an earlier row
for the same subscriber, expired lease with no earlier row, ready with
no earlier row. The expiry threshold is inclusive at the boundary (e.g.
at age 900 and max-age 900 a row isn't yet expired), as with outbox claims.
A leased row may still be delivered or awaiting acknowledgment; its lease
expiry is not proof of failure. A follower can be blocked behind another
row that an authorized dispatcher would first lease or prune. This is
diagnostic only, not a prediction of what a specific consent/allowlist
would deliver. No automatic recovery action is taken.

If active leases or the oldest age rise over several observations,
check the authorized worker and transport logs before restarting.
Review clock sync for future-dated observations. Check legacy/unknown
and expired rows against the dispatcher age policy. Never retry an
ambiguous send simply because the lease expired; validate downstream
receipt/idempotency capabilities first. No matching transport or real
provider credentials are needed for this inspection.
