"""Measure synthetic local chat requests, excluding adapter and network."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
N = 48


def run(directory):
    config = json.loads((ROOT / "examples/gateway.json").read_text())
    config["quota_db"] = str(directory / "measure.sqlite3")
    config["limits"] = {key: 300 for key in ("user", "chat", "global")}
    path = directory / "config.json"
    path.write_text(json.dumps(config))

    def measure(index):
        query = {"scope": "group", "addressed": True, "text": "Who dey play on 2025-08-16?",
                 "conversation_id": f"demo-chat-{index % 6}", "actor_id": f"demo-actor-{index}"}
        before = time.monotonic()
        result = subprocess.run(
            [sys.executable, "gitball_gateway.py", "--config", str(path)], cwd=ROOT,
            input=json.dumps(query), capture_output=True, text=True, timeout=10, check=True,
        )
        assert "Source: synthetic example" in result.stdout and not result.stderr
        return (time.monotonic() - before) * 1000

    before = time.monotonic()
    with ThreadPoolExecutor(max_workers=4) as pool:
        elapsed = sorted(pool.map(measure, range(N)))
    rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    print(f"{N} queries across 6 synthetic groups, 4 concurrent subprocess slots.")
    print(f"Median {statistics.median(elapsed):.1f} ms; p95 {elapsed[45]:.1f} ms; "
          f"aggregate {N/(time.monotonic()-before):.1f} replies/s; largest child RSS {rss} KiB (Linux).")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as path:
        run(Path(path))
