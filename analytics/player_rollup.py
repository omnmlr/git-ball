"""Build once from the pinned World Cup archive, then query compact player totals."""
import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import os

if __package__:
    from . import player_compare as source
else:
    import player_compare as source

SCHEMA = "gitball.wyscout.2018.player-rollup.v1"
MAX_ROLLUP_BYTES = 420_000
ROLLUP_SHA256 = "5b5c6ea24c580ea8ff0683f1b59037484bde0c725a478b925056ea54d0753da1"
PUBLISHED = datetime(2019, 5, 6, tzinfo=timezone.utc)


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def _digest(content):
    return hashlib.sha256(_canonical(content)).hexdigest()


def _exact_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("Duplicate rollup field.")
        obj[key] = value
    return obj


def _utc(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", value):
        raise ValueError("Expected UTC generation time (seconds precision).")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def _catalog(stats, aliases):
    header = source.historical_report([])
    header.pop("players")
    return {"archive": header, "stats": [stats[player] for player in sorted(stats)],
            "aliases": {key: sorted(players) for key, players in aliases.items()}}


def _stamp(now):
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("A timezone-aware operator clock is required.")
    return now.astimezone(timezone.utc)


def _now():
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class PlayerRollup:
    """Verified local index; construct through load_rollup, not user input."""

    generated_at: str
    _stats: dict
    _aliases: dict

    def compare(self, selectors):
        report = source.historical_report(source.select_players(self._stats, self._aliases, selectors))
        return report | {"rollup_generated_at": self.generated_at}


def load_rollup(path, *, now=None):
    """Bounded local read; no filesystem references may come from a chat request."""
    with Path(path).open("rb") as handle:
        payload = handle.read(MAX_ROLLUP_BYTES + 1)
    if len(payload) > MAX_ROLLUP_BYTES:
        raise ValueError("Player rollup exceeds its size limit.")
    result = json.loads(payload, object_pairs_hook=_exact_object)
    if (not isinstance(result, dict) or set(result) != {"schema", "generated_at", "content"}
            or result["schema"] != SCHEMA):
        raise ValueError("Unsupported player rollup schema.")
    generated = _utc(result["generated_at"])
    if not PUBLISHED <= generated <= _stamp(_now() if now is None else now):
        raise ValueError("Player rollup has an invalid generation clock.")
    content = result["content"]
    # Checks all data, aliases, exact summary fields and original source metadata
    # against the release pin. The generation time is intentionally not part of
    # that digest; it describes this local build, not event freshness.
    if _digest(content) != ROLLUP_SHA256:
        raise ValueError("Player rollup does not match the pinned historical summary.")
    return PlayerRollup(result["generated_at"],
                        {row["player_id"]: row for row in content["stats"]},
                        content["aliases"])


def build_rollup(events, players, output, *, now=None):
    """Verify full licensed source once and atomically publish static summaries."""
    output = Path(output)
    if output.resolve() in {Path(events).resolve(), Path(players).resolve()}:
        raise ValueError("Choose an output distinct from the source files.")
    # File writes are operator-local, never an API operation.
    event_rows = source.load_pinned(events, source.MAX_EVENTS_BYTES, source.EVENT_DIGESTS)
    player_rows = source.load_pinned(players, source.MAX_PLAYERS_BYTES, source.PLAYER_DIGESTS)
    stats, aliases = source.aggregate_archive(event_rows, player_rows)
    content = _catalog(stats, aliases)
    if _digest(content) != ROLLUP_SHA256:
        raise ValueError("Computed player rollup differs from the checked release pin.")
    generated = _stamp(_now() if now is None else now).replace(microsecond=0)
    if generated < PUBLISHED:
        raise ValueError("Operator clock predates the archive release.")
    output_bytes = _canonical({"schema": SCHEMA, "content": content, "generated_at":
                              generated.isoformat(timespec="seconds").replace("+00:00", "Z")}) + b"\n"
    if len(output_bytes) > MAX_ROLLUP_BYTES:
        raise ValueError("Computed player rollup exceeds its size limit.")
    handle = NamedTemporaryFile(dir=output.parent, delete=False)
    tmp = Path(handle.name)
    try:
        with handle:
            handle.write(output_bytes)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, output)
    finally:
        tmp.unlink(missing_ok=True)
    return len(stats)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="action")
    build = sub.add_parser("build")
    build.add_argument("--events", required=True, type=Path)
    build.add_argument("--players", required=True, type=Path)
    build.add_argument("--out", required=True, type=Path)
    compare = sub.add_parser("compare")
    compare.add_argument("--index", required=True, type=Path)
    compare.add_argument("player", nargs="+")
    args = parser.parse_args(argv)
    try:
        if args.action == "build":
            print(f"Wrote {build_rollup(args.events, args.players, args.out)} historical summaries.")
        else:
            print(json.dumps(load_rollup(args.index).compare(args.player), ensure_ascii=False, indent=2))
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        parser.exit(2, f"Player rollup unavailable: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
