"""Measure synthetic GitBall gateway/SQLite concurrency, without network or AI."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import resource
import sqlite3
import statistics
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gitball_gateway import response

CLOCK = datetime(2025, 8, 16, 18, tzinfo=timezone.utc)
QUERIES = ("Who dey play on 2025-08-16?", "Results on 2025-08-16")
SOURCE = "Source: synthetic benchmark"


def measure(users, workers, noisy, state):
    config = {
        "synthetic_demo": True,
        "data": str(ROOT / "examples" / "synthetic.json"),
        "quota_db": str(state),
        "source": "synthetic benchmark",
        "repo_url": "https://github.com/omnmlr/git-ball",
        # Raise only the global fixture cap to measure useful service work,
        # not just the existing default 180-request saturation point.
        "limits": {"global": users + noisy, "user": 12, "chat": 36},
    }
    total = users + noisy
    # Feed legitimate users and a single repetitive actor in separate chats.
    # Each noisy attempt occurs in its own turn in the interleaved workload.
    def lane(slot):
        samples = []
        for index in range(slot, total, workers):
            # Spread precisely 'noisy' attempts across the job.
            is_noisy = (index + 1) * noisy // total > index * noisy // total
            event = {"scope": "group", "addressed": True, "text": QUERIES[index % 2],
                     "actor_id": "noisy-actor" if is_noisy else f"benchmark-user-{index}",
                     "conversation_id": "noisy-chat" if is_noisy else f"benchmark-chat-{index // 12}"}
            start = time.perf_counter_ns()
            try:
                answer = response(event, config, CLOCK)
                expected = "Arsenal vs Everton" if index % 2 == 0 else "Aston Villa 0–0 Newcastle United"
                outcome = "served" if SOURCE in answer and expected in answer else "throttled" if not answer else "unexpected"
            except (OSError, sqlite3.Error, ValueError):
                outcome = "error"
            latency = (time.perf_counter_ns() - start) / 1_000_000
            samples.append((is_noisy, outcome, latency))
        return samples

    before = time.perf_counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = [sample for batch in pool.map(lane, range(workers)) for sample in batch]
    duration = time.perf_counter() - before
    counts = {group: {outcome: sum(noisy_user == kind and observed == outcome
                                  for noisy_user, observed, _ in results)
                      for outcome in ("served", "throttled", "unexpected", "error")}
              for group, kind in (("distinct", False), ("repetitive_actor", True))}
    latencies = sorted(ms for is_noisy, outcome, ms in results if not is_noisy and outcome == "served")
    if not latencies:
        raise RuntimeError("No legitimate requests were served.")
    return {
        "workload": "synthetic fixed window, local in-process message gateway",
        "users": users, "workers": workers, "repetitive_attempts": noisy,
        "counts": counts, "duration_s": round(duration, 3),
        "attempts_per_second": round(total / duration, 1),
        "peak_process_rss_mib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (2**20 if sys.platform == "darwin" else 1024), 1),
        "legitimate_p50_ms": round(statistics.median(latencies), 3),
        "legitimate_p95_ms": round(latencies[math.ceil(.95 * len(latencies)) - 1], 3),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--users", type=int, choices=(100, 1000, 10000), default=100)
    parser.add_argument("--workers", type=int, choices=(1, 2, 4, 8), default=4)
    parser.add_argument("--noisy", type=int, choices=(0, 100, 1000), default=100)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="gitball-bench-") as tmp:
        result = measure(args.users, args.workers, args.noisy, Path(tmp) / "quota.sqlite3")
    print(json.dumps(result, sort_keys=True))
    groups = result["counts"]
    if groups["distinct"]["served"] != args.users or groups["repetitive_actor"]["served"] != min(args.noisy, 12):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
