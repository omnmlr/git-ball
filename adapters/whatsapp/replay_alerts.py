"""Offline-only alert dispatch through a SQLite fixture, never a network transport."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from alerts import Alerts

SYNTHETIC_CHAT = re.compile(r"wa:fixture-[a-z0-9-]{1,40}\Z")


def dispatch(outbox, sink_path, allow, now, *, limit=10, crash_after_send=False):
    if (type(limit) is not int or not 1 <= limit <= 25 or type(now) is not int
            or not 0 <= now <= 2**62 or not 1 <= len(allow) <= 100
            or any(not SYNTHETIC_CHAT.fullmatch(chat) for chat in allow)
            or Path(outbox.path).resolve() == Path(sink_path).resolve()):
        raise ValueError("Use explicit synthetic chats, distinct databases, and a bounded run.")
    summary = {"delivered": 0, "already_delivered": 0}
    with closing(sqlite3.connect(sink_path)) as sink:
        with sink:
            sink.execute("""CREATE TABLE IF NOT EXISTS deliveries (
                notice INTEGER PRIMARY KEY, class TEXT NOT NULL,
                recipient TEXT NOT NULL, body TEXT NOT NULL)""")
        for _ in range(limit):
            row = outbox.claim(now, lease_seconds=60, platform="whatsapp", max_age=900,
                               allowed_chats=tuple(sorted(allow)))
            if row is None:
                break
            label = {"correction": "Score correction", "score_update": "Score update",
                     "fulltime": "Full time"}[row["kind"]]
            message = f'{label}: {row["home"]}–{row["away"]}'
            # A persistent fake transport can deduplicate by notice id. This is not a
            # claim about Baileys or a production transport's ambiguous send semantics.
            with sink:
                created = sink.execute("INSERT OR IGNORE INTO deliveries VALUES(?,?,?,?)",
                                       (row["id"], row["kind"], row["chat_id"], message)).rowcount
                stored = sink.execute("SELECT class,recipient,body FROM deliveries WHERE notice=?",
                                      (row["id"],)).fetchone()
                if stored != (row["kind"], row["chat_id"], message):
                    raise ValueError("The sink belongs to another fixture or contains inconsistent data.")
            if crash_after_send:
                raise InterruptedError("Simulated interruption before outbox acknowledgment.")
            if not outbox.ack(row["id"], row["receipt"]):
                raise RuntimeError("The durable notice lease was lost before acknowledgment.")
            summary["delivered" if created else "already_delivered"] += 1
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline-replay", required=True, action="store_true")
    parser.add_argument("--outbox", type=Path, required=True)
    parser.add_argument("--sink", type=Path, required=True)
    parser.add_argument("--allow-fixture", action="append", required=True)
    parser.add_argument("--now", type=int, required=True)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--interrupt-after-send", action="store_true")
    args = parser.parse_args(argv)
    if (not args.outbox.is_file() or not all(SYNTHETIC_CHAT.fullmatch(x) for x in args.allow_fixture)
            or args.outbox.resolve() == args.sink.resolve() or not 1 <= args.limit <= 25
            or len(args.allow_fixture) > 100
            or not 0 <= args.now <= 2**62):
        parser.error("Use an existing fixture outbox and explicit synthetic recipients; no real chats.")
    try:
        result = dispatch(Alerts(args.outbox), args.sink, set(args.allow_fixture), args.now,
                          limit=args.limit, crash_after_send=args.interrupt_after_send)
    except InterruptedError as error:
        print(str(error), file=sys.stderr)
        return 75
    except (OSError, sqlite3.Error, ValueError, RuntimeError):
        print("Offline alert replay could not complete.", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
