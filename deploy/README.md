# Controlled pilot deployment

Use an isolated unprivileged user and keep credentials and state outside the checkout, with directory permissions 0700. A single instance per linked account is the safe default. Do not expose an inbound HTTP port for the WhatsApp client. An outbound-only pilot can use the Node client and Python engine on the same host. The WhatsApp user service is an illustrative template, not tested on a real host; match its command and environment to the adapter documentation before use.

- Pin the source commit and dependency lockfile; keep the sports-data cache separate from messaging account state.
- Do not treat a cloud budget alarm as a spending cap. No paid infrastructure is needed to run the local tests.
- Back up session state only to authorized encrypted storage, with strict access and retention; never put it in Git, chat, or environment diagnostics. Stop the process before taking a copy of file-based state. If linked access is withdrawn, do not restore old session credentials to evade that decision.
- Pilot telemetry: sample RSS/CPU, count authorized requests and skipped sends without body text, track provider age and error codes, and record candidate match event time versus observation time. A process benchmark does not establish WhatsApp network capacity.
- Disconnect from the phone’s linked-devices screen to end the pilot. Loss of the link, a suspension or policy restriction is an explicit stop, not an automatic account-replacement trigger.

## Rehearse the sports image layout offline

Run Python 3.10+ and an installed IANA time-zone database from a clean
checkout:

```sh
python3 deploy/stage-sports.py
```

The check recreates the sports image's Python COPY list and two required
example files in a disposable directory, then invokes the default sports
command and an addressed gateway snapshot table. It also checks that an
unaddressed group stays quiet, private favorites stay off by default,
unconfigured viewing returns no links and a disposable empty outbox reports
no follows. This catches a missing copied module even if the full-checkout
rehearsal passes. Do not use it to run an untrusted checkout.

No Docker daemon, image pull, secrets, network service, account, or live
data is needed. This is a host-Python layout check, not a real Docker build,
container isolation test, or deployment approval. The sports image does not
include messaging adapters or MCP; don't treat a passing result as packaging
or delivery evidence for those components.

## Local capacity and noisy-actor rehearsal

From the repository root on Linux or macOS:

```sh
for users in 100 1000 10000; do
  python3 deploy/bench_gateway.py --users "$users" --workers 4 --noisy 1000
done
```

This measures the in-process message handler, shared SQLite quota store, and
synthetic fixtures and results. Each run interleaves distinct users with a
single noisy actor. It uses one fixed quota window, retains the normal
user/group limits, and explicitly raises the benchmark's global threshold so
it measures useful work rather than just hitting the normal global limit.
Production defaults are unchanged. It starts no network service, sends no
messages, calls no providers, and creates only a temporary database.

Representative Linux result (Python 3.12.16; four workers): all 100/1,000/10,000
distinct users received valid results. In each run 988 of 1,000 repeated
requests from the same actor were suppressed. Legitimate-request p95 was
1.6, 2.6, and 4.7 ms respectively; peak process RSS was about 50 MiB at the
largest scale. These measurements exclude subprocess startup, request queue
wait, data ingestion, WhatsApp, HTTP, rendering, AI and internet traffic.
They are not deployable capacity or a provider quota measurement. To measure
the current subprocess adapter path separately, run
`python3 analytics/gateway_latency.py`.

## Pause and rollback rehearsal

To stop a real pilot, first stop the messaging adapter and disable its automatic
restart, then stop any alert dispatchers and provider-polling timers. Confirm
writers and listeners actually stopped. Treat an interrupted or unconfirmed
external send as ambiguous; never use a restart to force another send. If the
account link is withdrawn, stop and unlink it; do not restore old authentication.

Keep the pre-change code revision and private state separate. While writers are
stopped, use a SQLite-aware backup for each state database; copying just the
main file can omit committed WAL transactions. Retain related state and any
local delivery records from the same paused checkpoint. Verify integrity and
restore only into a new private staging directory first. Review schema
compatibility, retained consent, notification expiry, and pending sends before
resuming. Prefer an approved code-only rollback that preserves current compatible
state over restoring an older database. An old backup can resurrect withdrawn
subscriptions or replay notices; do not substitute it for current consent or
proof of delivery.

The synthetic check requires no account, provider, or service:

```sh
python3 -m unittest discover -s tests -p test_alert_rollback.py -v
```

It commits scores to a WAL, interrupts the offline replay after a synthetic
receipt but before acknowledgment, and restores both fixture databases into
fresh files. It checks lease timing, continued dispatch without a duplicate
fixture receipt, and preservation of another transport's pending queue. It
does not test a live stop command, restore account state, exercise a prior
schema, or establish exactly-once delivery for external platforms.
