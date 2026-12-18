"""Private, local preferences for trusted GitBall adapters; not an auth service."""
import argparse
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import unicodedata


PLATFORMS = frozenset(("local", "whatsapp", "telegram", "discord", "mcp"))
AI_MODES = ("sports-only", "minimal-ai", "full-ai")
ROLE_NAMES = frozenset(("member", "admin"))
REVISION = re.compile(r"[0-9a-f]{32}")
UNSET = object()
DM_EVENT = re.compile(r"[A-Za-z0-9_-]{1,128}\Z", re.ASCII)
DM_PAST_SECONDS = 120
DM_FUTURE_SECONDS = 15
APPLICATION_ID = 0x47425031  # "GBP1", GitBall Preferences v1
SCHEMA_VERSION = 1
SQLITE_HEADER = b"SQLite format 3\0"


class PreferenceConflict(RuntimeError):
    """Re-read current preferences before retrying a stale mutation."""


class PreferenceReplay(RuntimeError):
    """A mutable DM command was old, already accepted, or out of order."""


def _text(value, max_chars, max_bytes):
    if (not isinstance(value, str) or not 1 <= len(value) <= max_chars
            or value != value.strip()
            or any(unicodedata.category(ch)[0] == "C" or ch in "\u2028\u2029" for ch in value)
            or len(value.encode("utf-8")) > max_bytes):
        raise ValueError("Invalid identity or team value.")
    return value


def _teams(items):
    if not isinstance(items, (tuple, list)) or len(items) > 10:
        raise ValueError("Provide 0–10 favorite teams.")
    seen = set()
    result = []
    for raw in items:
        team = " ".join(unicodedata.normalize("NFC", _text(raw, 80, 180)).split())
        key = team.casefold()
        if key not in seen:
            result.append(team)
            seen.add(key)
    return tuple(result)


def _mode(value):
    if not isinstance(value, str) or value not in AI_MODES:
        raise ValueError("Choose sports-only, minimal-ai or full-ai.")
    return value


def _revision(expected):
    if expected is not None and (not isinstance(expected, str) or REVISION.fullmatch(expected) is None):
        raise ValueError("Expected a 32-character revision or None for a new record.")
    return expected


@dataclass(frozen=True)
class Actor:
    """Created by the authorized adapter, never by input from chat or API callers."""
    platform: str
    subject: str
    group: str | None = None
    group_role: str | None = None


@dataclass(frozen=True)
class Preferences:
    scope: str
    favorite_teams: tuple[str, ...] = ()
    ai_mode: str = "sports-only"
    revision: str | None = None


def _owned_private(info):
    return info.st_uid == os.geteuid() and info.st_mode & 0o077 == 0


def _open_private(path, flags):
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
        raise OSError("This private store requires POSIX file permission controls.")
    parent = path.parent.resolve()
    info = parent.stat()
    if not stat.S_ISDIR(info.st_mode) or not _owned_private(info):
        raise OSError("Use an operator-owned private directory (0700).")
    fd = os.open(parent / path.name, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not _owned_private(info) or info.st_nlink != 1:
            raise OSError("Use an operator-owned private file (0600), not a link.")
        return fd
    except BaseException:
        os.close(fd)
        raise


def _key(raw):
    if not isinstance(raw, bytes) or not 32 <= len(raw) <= 64:
        raise ValueError("A 32–64 byte operator-generated pseudonym key is required.")
    return raw


def read_key_file(path):
    """Read exactly the raw random bytes from an operator-only key file."""
    with os.fdopen(_open_private(Path(path), os.O_RDONLY), "rb") as stream:
        return _key(stream.read(65))


class PreferenceStore:
    """SQLite records keyed by purpose-separated HMACs, not chat identifiers."""

    def __init__(self, database, pseudonym_key):
        self._key = _key(pseudonym_key)
        path = Path(database)
        self._database = path.parent.resolve() / path.name
        fd = _open_private(self._database, os.O_RDWR | os.O_CREAT)
        try:
            # Refuse a foreign nonempty file before SQLite can even open its
            # journal or change a schema. SQLite stores application_id at 68.
            header = os.read(fd, 100)
            if header and (len(header) != 100 or not header.startswith(SQLITE_HEADER)
                           or int.from_bytes(header[68:72], "big") != APPLICATION_ID):
                raise PermissionError("Not a dedicated GitBall preference database.")
        finally:
            os.close(fd)
        # Only read journal mode. Never switch WAL or rewrite another format.
        # Recheck identity under a write lock to cover a first-start race.
        with self._connect(write=True) as db:
            if db.execute("PRAGMA journal_mode").fetchone()[0] != "delete":
                raise OSError("A GitBall preference store requires the local rollback journal.")
            app_id = db.execute("PRAGMA application_id").fetchone()[0]
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if app_id == APPLICATION_ID and version == SCHEMA_VERSION:
                stored = db.execute(
                    "SELECT salt, key_check FROM preference_store_identity WHERE singleton=1"
                ).fetchone()
                if stored is None or not hmac.compare_digest(stored[1], self._key_check(stored[0])):
                    raise PermissionError("The pseudonym key does not match this preference store.")
                return
            if header or app_id or version or self._database.stat().st_size != 0:
                raise PermissionError("Not a dedicated GitBall preference database.")
            db.execute(
                """CREATE TABLE preference_store_identity (
                    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                    salt BLOB NOT NULL,
                    key_check BLOB NOT NULL
                )"""
            )
            salt = secrets.token_bytes(32)
            db.execute(
                "INSERT INTO preference_store_identity VALUES (1, ?, ?)",
                (salt, self._key_check(salt)),
            )
            db.execute(
                """CREATE TABLE preferences (
                    scoped_key TEXT PRIMARY KEY,
                    favorite_teams TEXT NOT NULL,
                    ai_mode TEXT NOT NULL CHECK(ai_mode IN ('sports-only','minimal-ai','full-ai')),
                    revision TEXT NOT NULL
                )"""
            )
            db.execute(f"PRAGMA application_id={APPLICATION_ID}")
            db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    def _key_check(self, salt):
        return hmac.digest(self._key, b"gitball-preference-store:v1\0" + salt, "sha256")

    @contextmanager
    def _connect(self, *, write=False):
        db = sqlite3.connect(self._database, timeout=2.5, isolation_level=None)
        try:
            db.execute("PRAGMA secure_delete=ON")
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            if write:
                db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def _scope_key(self, actor, scope, *, admin=False):
        if not isinstance(actor, Actor) or not isinstance(actor.platform, str) or actor.platform not in PLATFORMS:
            raise PermissionError("An adapter-verified actor is required.")
        subject = _text(actor.subject, 128, 256)
        if scope == "user":
            owner = subject
        elif scope == "group":
            role = actor.group_role
            if (actor.group is None or not isinstance(role, str) or role not in ROLE_NAMES
                    or (admin and role != "admin")):
                raise PermissionError("Verified group membership or administrator authority is required.")
            owner = _text(actor.group, 128, 256)
        else:
            raise ValueError("Use user or group scope.")
        message = b"gitball-preferences:v1\0" + json.dumps(
            [actor.platform, scope, owner], ensure_ascii=False, separators=(",", ":"),
        ).encode("utf-8")
        return hmac.new(self._key, message, hashlib.sha256).hexdigest()

    @staticmethod
    def _read(db, key, scope):
        row = db.execute(
            "SELECT favorite_teams, ai_mode, revision FROM preferences WHERE scoped_key=?", (key,),
        ).fetchone()
        return Preferences(scope) if row is None else Preferences(
            scope, _teams(json.loads(row[0])), _mode(row[1]), _revision(row[2]),
        )

    def read(self, actor, scope="user"):
        key = self._scope_key(actor, scope)
        with self._connect() as db:
            return self._read(db, key, scope)

    def export(self, actor, scope="user"):
        key = self._scope_key(actor, scope, admin=True)
        with self._connect() as db:
            row = self._read(db, key, scope)
        output = asdict(row)
        output["favorite_teams"] = list(output["favorite_teams"])
        return output

    def update(self, actor, scope, *, expected_revision, favorite_teams=UNSET, ai_mode=UNSET):
        key = self._scope_key(actor, scope, admin=True)
        expected = _revision(expected_revision)
        if favorite_teams is UNSET and ai_mode is UNSET:
            raise ValueError("Supply at least one preference.")
        teams = _teams(favorite_teams) if favorite_teams is not UNSET else UNSET
        mode = _mode(ai_mode) if ai_mode is not UNSET else UNSET
        with self._connect(write=True) as db:
            old = self._read(db, key, scope)
            if old.revision != expected:
                raise PreferenceConflict("Preferences changed; re-read and retry.")
            teams = old.favorite_teams if teams is UNSET else teams
            mode = old.ai_mode if mode is UNSET else mode
            if (teams, mode) == (old.favorite_teams, old.ai_mode):
                return old
            revision = secrets.token_hex(16)
            db.execute(
                """INSERT INTO preferences(scoped_key, favorite_teams, ai_mode, revision)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(scoped_key) DO UPDATE SET favorite_teams=excluded.favorite_teams,
                       ai_mode=excluded.ai_mode, revision=excluded.revision""",
                (key, json.dumps(teams, ensure_ascii=False), mode, revision),
            )
        return Preferences(scope, teams, mode, revision)

    def update_whatsapp_favorites(self, actor, *, expected_revision, favorite_teams,
                                  event_id, occurred_at, received_at, delete_empty=False):
        """Change the favorites (not the AI mode) in a verified WhatsApp DM."""
        teams = _teams(favorite_teams)
        if type(delete_empty) is not bool or (delete_empty and teams):
            raise ValueError("Invalid adapter mutation metadata.")
        return self._update_whatsapp_preference(
            actor, expected_revision=expected_revision, favorite_teams=teams,
            event_id=event_id, occurred_at=occurred_at, received_at=received_at,
            delete_empty=delete_empty,
        )

    def update_whatsapp_ai_mode(self, actor, *, expected_revision, ai_mode,
                                event_id, occurred_at, received_at):
        """Save a requested mode only; this is not inference authorization."""
        return self._update_whatsapp_preference(
            actor, expected_revision=expected_revision, ai_mode=_mode(ai_mode),
            event_id=event_id, occurred_at=occurred_at, received_at=received_at,
        )

    def _update_whatsapp_preference(self, actor, *, expected_revision,
                                    event_id, occurred_at, received_at,
                                    favorite_teams=UNSET, ai_mode=UNSET, delete_empty=False):
        """Fence both commands using one per-user order and receipt transaction."""
        scope = "user"
        key = self._scope_key(actor, scope)
        expected = _revision(expected_revision)
        if actor.platform != "whatsapp" or actor.group is not None or actor.group_role is not None:
            raise PermissionError("A verified private WhatsApp actor is required.")
        if (not isinstance(event_id, str) or DM_EVENT.fullmatch(event_id) is None
                or any(type(n) is not int or not 0 <= n <= 2**62 for n in (occurred_at, received_at))):
            raise ValueError("Invalid adapter mutation metadata.")
        # Keep the original receipt domain and tables so old favorite receipts
        # still fence all WhatsApp DM preference mutations after an upgrade.
        receipt = hmac.new(self._key, b"gitball-favorites-receipt:v1\0" + key.encode("ascii")
                           + b"\0" + event_id.encode("ascii"), hashlib.sha256).hexdigest()
        expiry = occurred_at + DM_PAST_SECONDS
        with self._connect(write=True) as db:
            # Execute DDL transactionally; executescript would commit early.
            db.execute("CREATE TABLE IF NOT EXISTS favorite_dm_clock "
                       "(singleton INTEGER PRIMARY KEY CHECK(singleton=1), received INTEGER NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS favorite_dm_order "
                       "(scoped_key TEXT PRIMARY KEY, occurred INTEGER NOT NULL, expires INTEGER NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS favorite_dm_receipt "
                       "(digest TEXT PRIMARY KEY, expires INTEGER NOT NULL)")
            db.execute("CREATE INDEX IF NOT EXISTS favorite_dm_order_expires ON favorite_dm_order(expires)")
            db.execute("CREATE INDEX IF NOT EXISTS favorite_dm_receipt_expires ON favorite_dm_receipt(expires)")
            floor = db.execute("SELECT received FROM favorite_dm_clock WHERE singleton=1").fetchone()
            wall = max(received_at, floor[0] if floor else 0)
            if expiry < wall or occurred_at > received_at + DM_FUTURE_SECONDS:
                raise PreferenceReplay("Send a fresh private command.")
            old = self._read(db, key, scope)
            if old.revision != expected:
                raise PreferenceConflict("Preferences changed; re-read and retry.")
            db.execute("DELETE FROM favorite_dm_order WHERE expires < ?", (wall,))
            db.execute("DELETE FROM favorite_dm_receipt WHERE expires < ?", (wall,))
            prior = db.execute("SELECT occurred FROM favorite_dm_order WHERE scoped_key=?", (key,)).fetchone()
            seen = db.execute("SELECT 1 FROM favorite_dm_receipt WHERE digest=?", (receipt,)).fetchone()
            if seen is not None or (prior is not None and occurred_at <= prior[0]):
                raise PreferenceReplay("Send a fresh private command.")
            db.execute("INSERT INTO favorite_dm_clock VALUES (1,?) ON CONFLICT(singleton) "
                       "DO UPDATE SET received=excluded.received", (wall,))
            db.execute("INSERT INTO favorite_dm_order VALUES (?,?,?) ON CONFLICT(scoped_key) "
                       "DO UPDATE SET occurred=excluded.occurred, expires=excluded.expires", (key, occurred_at, expiry))
            db.execute("INSERT INTO favorite_dm_receipt VALUES (?,?)", (receipt, expiry))
            if delete_empty and old.ai_mode == "sports-only":
                db.execute("DELETE FROM preferences WHERE scoped_key=?", (key,))
                return Preferences(scope)
            teams = old.favorite_teams if favorite_teams is UNSET else favorite_teams
            mode = old.ai_mode if ai_mode is UNSET else ai_mode
            if (teams, mode) == (old.favorite_teams, old.ai_mode):
                return old
            revision = secrets.token_hex(16)
            db.execute(
                """INSERT INTO preferences(scoped_key, favorite_teams, ai_mode, revision)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(scoped_key) DO UPDATE SET favorite_teams=excluded.favorite_teams,
                       ai_mode=excluded.ai_mode, revision=excluded.revision""",
                (key, json.dumps(teams, ensure_ascii=False), mode, revision),
            )
            return Preferences(scope, teams, mode, revision)


    def delete(self, actor, scope, *, expected_revision):
        key = self._scope_key(actor, scope, admin=True)
        expected = _revision(expected_revision)
        with self._connect(write=True) as db:
            old = self._read(db, key, scope)
            if old.revision != expected:
                raise PreferenceConflict("Preferences changed; re-read and retry.")
            db.execute("DELETE FROM preferences WHERE scoped_key=?", (key,))
        return Preferences(scope)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--key-file", required=True, type=Path)
    parser.add_argument("--actor", required=True, help="local demo alias, not a phone number or platform ID")
    parser.add_argument("--group", help="local demo group alias (omitting it selects user scope)")
    parser.add_argument("--group-admin", action="store_true", help="operator grants group authority in this local demo only")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("get")
    commands.add_parser("export")
    update = commands.add_parser("set")
    update.add_argument("--revision", required=True)
    update.add_argument("--ai-mode", choices=AI_MODES, default=UNSET)
    teams = update.add_mutually_exclusive_group()
    teams.add_argument("--favorite-team", action="append", default=argparse.SUPPRESS)
    teams.add_argument("--clear-favorites", action="store_true")
    delete = commands.add_parser("delete")
    delete.add_argument("--revision", required=True)
    args = parser.parse_args()
    if args.group_admin and not args.group:
        parser.error("--group-admin requires --group")
    try:
        actor = Actor("local", args.actor, args.group,
                      ("admin" if args.group_admin else "member") if args.group else None)
        scope = "group" if args.group else "user"
        store = PreferenceStore(args.database, read_key_file(args.key_file))
        if args.command == "get":
            result = asdict(store.read(actor, scope))
        elif args.command == "export":
            result = store.export(actor, scope)
        else:
            expected = None if args.revision == "new" else args.revision
            if args.command == "delete":
                result = asdict(store.delete(actor, scope, expected_revision=expected))
            else:
                result = asdict(store.update(actor, scope, expected_revision=expected,
                                             favorite_teams=[] if args.clear_favorites else getattr(args, "favorite_team", UNSET),
                                             ai_mode=args.ai_mode))
        print(json.dumps(result, ensure_ascii=False))
    except PreferenceConflict as exc:
        parser.exit(3, str(exc) + "\n")
    except (PermissionError, ValueError) as exc:
        parser.exit(2, str(exc) + "\n")
    except (OSError, sqlite3.Error):
        parser.exit(2, "Preferences unavailable. Check private file permissions and retry locally.\n")


if __name__ == "__main__":
    main()
