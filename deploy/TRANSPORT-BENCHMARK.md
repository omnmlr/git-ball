# Offline WhatsApp-to-gateway latency

From the repository root on Linux/macOS with Node 22 and Python 3:

```sh
node analytics/adapter_gateway_latency.mjs
```

This sends 48 addressed synthetic group events through the **actual WhatsApp
router and subprocess launcher** per run, with one, four and eight local
concurrency slots. It verifies every response against the shipped fixture and
requires unaddressed messages to stop at the router. Each run uses a private
temporary SQLite database warmed with one valid untimed request; default quota
limits apply. Nothing is sent, no Baileys session or provider is opened, no AI
is called, and no historic traffic or configuration is read. For a shorter
correctness-only run, pass `--smoke`.

Each p50/p95 measures time from entering the router to receiving the result
from the local child, including process startup, SQLite and fixture loading.
The benchmark also reports end-to-end run wall time and local replies/second
across the slots; it does not measure waiting for a slot. Use the same machine
and versions when comparing runs, and repeat several times before drawing
conclusions. This complements, rather than replaces, the in-process
[`bench_gateway.py`](bench_gateway.py) load test.

The current Baileys pilot serializes work for one account and caps the pending
queue. The concurrent runs only show how colocated local gateway work shares
resources; they are not a recommendation to parallelize Baileys sends,
increase its pending queue or assume any external throughput. For the pilot,
keep the existing queue and one instance per authorized account. Account and
network throughput, provider limits, fixture cache size, container resource
ceilings and end-to-end send delay all remain unmeasured here.
