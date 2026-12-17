"""Measure local parse/normalize/query time, not provider or chat latency."""
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gitball import load_matches, reply

payload = Path(sys.argv[1]).read_text(encoding="utf-8")
source_zone, viewer_zone = ZoneInfo("Europe/London"), ZoneInfo("Africa/Lagos")
clock = datetime(2025, 8, 17, tzinfo=timezone.utc)
runs = []
for _ in range(8):
    start = time.perf_counter()
    for _ in range(100):
        matches = tuple(load_matches(json.loads(payload), source_zone))
        response = reply("Results on 2025-08-15", matches, clock, viewer_zone, "OpenFootball")
        assert "Liverpool FC 4–2 AFC Bournemouth" in response
    runs.append((time.perf_counter() - start) * 10)
print(f"Rows: {len(matches)}. Mean per query in each batch (ms):")
print(f"Median {statistics.median(runs):.3f}; range {min(runs):.3f}–{max(runs):.3f}")
