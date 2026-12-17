# Football event replay checkpoint

This local ledger consumes **explicit** event evidence from a trusted adapter
or a fixture. It does not fetch an event feed, infer events from a score,
dispatch messages, or establish real-time provider coverage.

```sh
d=$(mktemp -d)
python3 match_events.py --db "$d/replay.sqlite3" --replay examples/match-events-demo.json
python3 match_events.py --db "$d/replay.sqlite3" --replay examples/match-events-demo.json
rm -rf -- "$d"
```

The **synthetic** file contains kickoff, a home goal, an overturned goal,
halftime, second-half kickoff and fulltime. The first command records six events
in order; the second starts a fresh process and records no new events. It
reports six duplicates from durable state.

## Adapter contract

- Keep each `provider` and `match_id` isolated. A stable `source_ref` identifies
  each event within the source. It is not fetched or taken as permission to
  redistribute anything.
- Supply a gap-free `sequence` starting at 1; never assign it using the score
  or timestamp alone. This proof supports at most 1,024 events per match.
  Reject whole batches with conflicts or gaps; reconcile missing provider
  evidence before continuing. A repeat with a different local observation
  time but the same event is still a duplicate and preserves the first
  time recorded.
- Supply separate `event_time` and `observed_at` values with explicit offsets;
  both are normalized to UTC. The ledger has no delivery timestamp. Adapters
  must handle missing or ambiguous event times without guessing.
- Supply a score for each event. A goal identifies the source-reported side;
  an overturned goal references the earlier goal sequence and must reduce
  the correct side by one. Phase changes cannot introduce unreported goals.
  A late correction after fulltime preserves the match's phase. Duplicate
  corrections do not produce new state changes.
- This slice supports the basic two-half match lifecycle and overturned goals.
  It intentionally rejects partial timelines, merged-provider streams,
  shootouts, extra time, reversals of overturns, and other unimplemented
  event types. There is no per-user fan-out or personal data.

Use one local, operator-owned SQLite file and keep provider payloads and logs
within your data-use agreement. Do not turn this CLI into an unauthenticated
network endpoint. Integrating the event ledger with alert delivery needs an
atomic outbox bridge or an explicitly idempotent projection and crash tests.
Do not run a second independent database write and call that end-to-end
exact-once delivery.
