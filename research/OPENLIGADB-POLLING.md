# Central OpenLigaDB matchday polling

Use one private, operator-owned poller for Bundesliga (bl1). This adapter
implements the [OpenLigaDB fair-use terms](https://www.openligadb.de/en/terms-of-use)
and uses the provider's [documented change and matchday routes](https://github.com/OpenLigaDB/OpenLigaDB-Samples/blob/master/README.md).
The source is community-curated fixture and result data, not a realtime feed.
A kickoff schedule does not establish play, goals, assists, VAR, or postponement.

## Operator run

Use a private POSIX directory owned by the service user, a monitored operator
email, and one explicit season start year and Bundesliga matchday:

    python3 sports_poll.py --state /var/lib/gitball/openligadb.db --cache /var/lib/gitball/bundesliga.json --season SEASON_START_YEAR --matchday MATCHDAY_NUMBER --contact OPERATOR_EMAIL

Optionally pass --alerts-db to connect the local outbox. Only confirmed
full-time score versions with explicitly zoned provider modification times
may reach the outbox. A full-time notice requires a recently verified
unfinished snapshot of the same fixture and a later, explicitly zoned result
timestamp observed after kickoff. Initial archives, missing timestamps,
interrupted updates, and stale baselines do not establish a transition.
Only subscriptions present before the result download and still enabled at
enqueue are eligible. Replays cannot backfill the notice to new subscribers.
The adapter does not infer VAR or send decreasing-score corrections.
No network messaging is done.

Use a local timer, e.g. every 30 seconds, with one persistent local SQLite
state on one host. Timer invocations are not API calls. One due run makes
at most one call, with at least 60 seconds plus jitter between requests,
including between a changed marker and the corresponding full fetch.
Outside the window from 15 minutes before to three hours after a scheduled,
unfinished kickoff, probes wait up to eight hours or resume as a match
window approaches. Allow both separately gated startup calls to complete.
Do not run duplicate per-user or per-subscription readers.

The monitored contact appears in User-Agent as required by the provider. Do
not provide a chat user's address. No API key, paid service or public port is
needed. Keep the database, lock and outbox in an operator-owned directory.
Serve from the cache with data attribution; comply with the separate ODbL
redistribution rules and do not embed upstream club image URLs.

## Offline cache status

From the source checkout on POSIX, the operator can inspect the poller's
published regular cache file without opening the poll state or outbox:

    python3 -m gitball_snapshot_status --cache /var/lib/gitball/bundesliga.json

JSON reports `fresh` (exit 0) when the last successful matching check
was at most 15 minutes ago and the poller has not marked the cache stale.
It separately reports the age of the last full download; a successful
matching probe may refresh the check without downloading again. A stale
cache exits 1. Missing, unreadable or contradictory cache data exits 2
(`missing` or `ambiguous`). Unconfirmed fixtures are not live; finished
fixtures without a unique recorded score are counted separately. An
optional explicitly zoned `--as-of` is useful in offline rehearsals.

This is an advisory cache inspection, not a test of the provider's
availability, observed live events or external delivery. Outside an active
match window a healthy poller may intentionally wait hours between
checks. The command aggregates only the configured round and publishes no
match IDs, names, scores, private paths or credentials. It does not call
the provider, take a lock or modify files.

## Output and restart behavior

Schema: observed_at is the last full download time (explicit UTC offset);
checked_at is the last successful full fetch or matching probe time
(explicit UTC offset). Neither is a provider event time. stale is true
when a change awaits download, a provider attempt failed or the previous
attempt was interrupted. season is an integer season start year, matchday
an integer 1–34, and provider is openligadb. matches contain match_id,
kickoff with explicit offset, home, away, status (scheduled, unconfirmed,
or finished), score (null or confirmed full-time pair), and nullable
source_updated_at (explicit offset). All times serialized in UTC. A same-
marker check sets checked_at without rewriting observed_at. A failure,
interruption or pending change advances neither evidence timestamp. The
last verified rows stay available as old evidence; interpretation should
clearly label their age and must never claim confirmed live scores.

A committed reservation survives crash/restart, and a pending marker
remains attached to its full fetch. 429s/outages use exponential backoff
and valid Retry-After on 429/503 sets a floor. Access denials or missing
routes impose at least a 24-hour wait. Do not route around a provider
denial. Keep the system clock synchronized. State is pinned to its round.
To change rounds, stop the poller, wait until the previously persisted
next_at UTC Unix timestamp (which includes backoff and Retry-After), archive
the old state and snapshot as a pair, then create a fresh state/snapshot
for the new round. Until then, show the old matchday only as historical.
The lock covers the chosen state path on one host; separately deployed
replicas need a shared leader/lease before API contact.

## Evidence

Run python3 -m unittest discover -s tests -p test_sports_poll.py -v.
These synthetic tests verify the request URL and User-Agent without contacting
the provider, spacing, deferred full fetch, process exclusion, restart,
outage, explicit selector validation and no fabricated live state. No live
provider, endpoint or transport was qualified by this change.
