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
