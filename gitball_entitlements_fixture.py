"""Vendor-neutral offline subscription fixture; no billing or network ingress."""
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3
import stat

VERSION = "gitball.ai-entitlement.fixture.v1"
SIGNING_DOMAIN = b"gitball:ai-entitlement:fixture:v1\0"
APPLICATION_ID = 0x47424531  # GBE1, fixture store only
MAX_BODY = 4096
MAX_SEQUENCE = 256
MAX_PERIOD = 32 * 24 * 60 * 60
MAX_TIME = 2**62
SCHEMA = frozenset(("version", "environment", "event_id", "subscription", "plan",
                    "currency", "amount_minor", "sequence", "state", "occurred_at", "valid_until"))
STATES = frozenset(("active", "suspended", "expired"))


class FixtureError(ValueError):
    """Safe fixture error; never includes callback content or signing material."""


def _demo_id(prefix, value):
    return isinstance(value, str) and re.fullmatch(
        prefix + r"_demo_[a-z0-9][a-z0-9_-]{0,39}", value, re.ASCII) is not None


def _clock(value):
    if type(value) is not int or not 0 <= value <= MAX_TIME:
        raise FixtureError("Use a bounded trusted fixture clock.")
    return value


def _unique_object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise FixtureError("Repeated fixture field.")
        result[key] = value
    return result


@dataclass(frozen=True)
class DemoPlan:
    account: str
    plan: str
    currency: str
    amount_minor: int

    def __post_init__(self):
        if (not _demo_id("account", self.account) or not _demo_id("plan", self.plan)
                or not isinstance(self.currency, str) or self.currency not in {"NGN", "USD"}
                or type(self.amount_minor) is not int or not 1 <= self.amount_minor <= 10_000_000):
            raise FixtureError("Invalid operator fixture plan.")


@dataclass(frozen=True)
class Access:
    state: str
    hosted_ai: bool
    sports_only: bool = True


def _verify(raw, signature, key):
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_BODY:
        raise FixtureError("Invalid fixture body size.")
    if not isinstance(signature, str) or re.fullmatch(r"[0-9a-f]{64}", signature, re.ASCII) is None:
        raise FixtureError("Invalid fixture signature.")
    digest = hmac.digest(key, SIGNING_DOMAIN + raw, "sha256").hex()
    if not hmac.compare_digest(signature, digest):
        raise FixtureError("Invalid fixture signature.")
    try:
        event = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    except (UnicodeError, ValueError, RecursionError):
        raise FixtureError("Invalid fixture JSON.") from None
    if (not isinstance(event, dict) or set(event) != SCHEMA or event["version"] != VERSION
            or event["environment"] != "test" or not _demo_id("event", event["event_id"])
            or not _demo_id("subscription", event["subscription"])
            or type(event["sequence"]) is not int or not 1 <= event["sequence"] <= MAX_SEQUENCE
            or not isinstance(event["state"], str) or event["state"] not in STATES):
        raise FixtureError("Expected the exact synthetic event format.")
    _clock(event["occurred_at"])
    _clock(event["valid_until"])
    return event


def _private_file(path):
    path = Path(path)
    if (os.name != "posix" or not hasattr(os, "O_NOFOLLOW") or not path.is_absolute()
            or path.parent.resolve() != path.parent
            or path.is_relative_to(Path(__file__).resolve().parent)):
        raise FixtureError("Use a dedicated private fixture directory outside the checkout.")
    parent = path.parent.stat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid() or parent.st_mode & 0o077:
        raise FixtureError("Use an operator-owned private fixture directory.")
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    fd = os.open(path, flags, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_mode & 0o077 or info.st_nlink != 1):
            raise FixtureError("Use an operator-owned private fixture file.")
        header = os.read(fd, 100)
        if (header and (len(header) != 100 or not header.startswith(b"SQLite format 3\0")
                        or int.from_bytes(header[68:72], "big") != APPLICATION_ID)):
            raise FixtureError("Refusing a non-fixture database.")
        return path, bool(header)
    finally:
        os.close(fd)


class SandboxEntitlements:
    """Deterministic local ledger; not a webhook, account store or feature gate."""

    def __init__(self, database, plans, signing_key, *, sandbox_confirmed=False):
        if sandbox_confirmed is not True or type(signing_key) is not bytes or not 32 <= len(signing_key) <= 64:
            raise FixtureError("Explicit sandbox consent and a dedicated fixture signing key required.")
        if type(plans) is not dict or not 1 <= len(plans) <= 64:
            raise FixtureError("Supply a fixed mapping of demo subscriptions.")
        if (any(not _demo_id("subscription", sub) or not isinstance(plan, DemoPlan)
                for sub, plan in plans.items()) or len({plan.account for plan in plans.values()}) != len(plans)):
            raise FixtureError("Use one operator-mapped demo subscription per demo account.")
        self._plans = plans.copy()
        self._by_account = {plan.account: sub for sub, plan in self._plans.items()}
        self._key = signing_key
        mapping = json.dumps({sub: asdict(plan) for sub, plan in self._plans.items()}, sort_keys=True)
        fingerprint = hashlib.sha256(mapping.encode("utf-8")).hexdigest()
        self._path, existing = _private_file(database)
        with self._db(write=True) as db:
            identified = db.execute("PRAGMA application_id").fetchone()[0]
            if db.execute("PRAGMA journal_mode").fetchone()[0] != "delete":
                raise FixtureError("Use the fixture rollback journal.")
            if identified == APPLICATION_ID and db.execute("PRAGMA user_version").fetchone()[0] == 1:
                current = db.execute("SELECT mapping FROM fixture_identity WHERE id = 1").fetchone()
                if current != (fingerprint,):
                    raise FixtureError("Use a fresh fixture database for a different operator mapping.")
                return
            if existing or identified or self._path.stat().st_size:
                raise FixtureError("Refusing an uninitialized non-fixture store.")
            db.execute("CREATE TABLE fixture_identity (id INTEGER PRIMARY KEY CHECK(id=1), mapping TEXT NOT NULL)")
            db.execute("INSERT INTO fixture_identity VALUES(1,?)", (fingerprint,))
            db.execute("CREATE TABLE fixture_subscription ("
                       "subscription TEXT PRIMARY KEY, seq INTEGER NOT NULL, occurred INTEGER NOT NULL,"
                       " state TEXT NOT NULL, valid_until INTEGER NOT NULL)")
            db.execute("CREATE TABLE fixture_receipt ("
                       " id_digest TEXT PRIMARY KEY, body_digest TEXT NOT NULL)")
            db.execute(f"PRAGMA application_id={APPLICATION_ID}")
            db.execute("PRAGMA user_version=1")

    @contextmanager
    def _db(self, *, write=False):
        db = sqlite3.connect(self._path, timeout=2, isolation_level=None)
        try:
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

    def apply(self, raw, signature, *, now):
        now = _clock(now)
        event = _verify(raw, signature, self._key)
        sub = event["subscription"]
        plan = self._plans.get(sub)
        if (plan is None or event["plan"] != plan.plan or event["currency"] != plan.currency
                or type(event["amount_minor"]) is not int or event["amount_minor"] != plan.amount_minor):
            raise FixtureError("Event does not match the operator's fixture mapping.")
        state, seq = event["state"], event["sequence"]
        occurred, valid_until = event["occurred_at"], event["valid_until"]
        if (occurred > now or valid_until > occurred + MAX_PERIOD
                or (state == "active" and valid_until <= occurred)
                or (state == "expired" and valid_until > occurred)):
            raise FixtureError("Invalid fixture period or event clock.")
        identity = hashlib.sha256(event["event_id"].encode("ascii")).hexdigest()
        body = hashlib.sha256(raw).hexdigest()
        with self._db(write=True) as db:
            prior_receipt = db.execute("SELECT body_digest FROM fixture_receipt WHERE id_digest=?", (identity,)).fetchone()
            if prior_receipt is not None:
                if prior_receipt != (body,):
                    raise FixtureError("Conflicting fixture event ID.")
                return "duplicate"
            previous = db.execute(
                "SELECT seq, occurred FROM fixture_subscription WHERE subscription=?", (sub,),
            ).fetchone()
            if (seq != (previous[0] + 1 if previous else 1)
                    or (previous is not None and occurred < previous[1])):
                raise FixtureError("Out-of-order fixture event.")
            db.execute("INSERT INTO fixture_subscription VALUES (?,?,?,?,?) ON CONFLICT(subscription) "
                       "DO UPDATE SET seq=excluded.seq, occurred=excluded.occurred,"
                       " state=excluded.state, valid_until=excluded.valid_until",
                       (sub, seq, occurred, state, valid_until))
            db.execute("INSERT INTO fixture_receipt VALUES (?,?)", (identity, body))
        return "accepted"

    def access(self, account, *, now):
        now = _clock(now)
        if not _demo_id("account", account) or account not in self._by_account:
            return Access("unsubscribed", False)
        with self._db() as db:
            row = db.execute("SELECT state, occurred, valid_until FROM fixture_subscription WHERE subscription=?",
                             (self._by_account[account],)).fetchone()
        if row is None or now < row[1]:
            return Access("unsubscribed", False)
        if row[0] == "suspended":
            return Access("suspended", False)
        if row[0] == "expired" or now >= row[2]:
            return Access("expired", False)
        return Access("active", True)
