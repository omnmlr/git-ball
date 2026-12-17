"""Local, transport-agnostic subscriptions and durable notification queue.

Only trusted, authenticated adapters may construct Destination objects. Chat
and topic IDs are routing metadata, not user-entered command arguments.
An observation's sequence must increase per provider/match; it is not a score.
Call apply_observation once per polled match, not once per subscriber. Callers
must normalize official corrections into observations with correction=True.
"""
from dataclasses import dataclass
from contextlib import closing
import sqlite3
from time import time
from uuid import uuid4


@dataclass(frozen=True)
class Destination:
    platform: str
    chat_id: str
    topic_id: str = ''
    group: bool = False
    admin: bool = False


@dataclass(frozen=True)
class Observation:
    provider: str
    match_id: str
    sequence: int
    home: int
    away: int
    correction: bool = False


class Alerts:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS subscriptions (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  provider TEXT NOT NULL, match_id TEXT NOT NULL,
                  platform TEXT NOT NULL, chat_id TEXT NOT NULL, topic_id TEXT NOT NULL,
                  UNIQUE(provider, match_id, platform, chat_id, topic_id));
                CREATE TABLE IF NOT EXISTS scores (
                  provider TEXT NOT NULL, match_id TEXT NOT NULL,
                  seq INTEGER NOT NULL, home INTEGER NOT NULL, away INTEGER NOT NULL,
                  PRIMARY KEY(provider, match_id));
                CREATE TABLE IF NOT EXISTS notice (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  sub INTEGER NOT NULL REFERENCES subscriptions(id) ON DELETE CASCADE,
                  seq INTEGER NOT NULL, home INTEGER NOT NULL, away INTEGER NOT NULL,
                  kind TEXT NOT NULL, lease_until INTEGER, receipt TEXT, observed_at INTEGER,
                  UNIQUE(sub, seq));
            """)
            # Serialize upgrades when the HTTP-free gateway and dispatcher start together.
            db.execute('BEGIN IMMEDIATE')
            fields = {row[1] for row in db.execute('PRAGMA table_info(notice)')}
            if 'observed_at' not in fields:
                db.execute('ALTER TABLE notice ADD COLUMN observed_at INTEGER')

    def _db(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        return db

    def set_subscription(self, provider, match_id, destination, enabled=True):
        """Returns True only when opt-in state changed. No historical backfill."""
        if destination.group and destination.admin is not True:
            raise PermissionError('Group subscriptions require a verified admin.')
        key = (provider, match_id, destination.platform, destination.chat_id, destination.topic_id)
        if any(not isinstance(x, str) or len(x) > 200 for x in key) or not all(key[:4]):
            raise ValueError('Invalid source or destination identity.')
        with closing(self._db()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            if enabled:
                sql = 'INSERT OR IGNORE INTO subscriptions(provider,match_id,platform,chat_id,topic_id) VALUES(?,?,?,?,?)'
            else:
                sql = 'DELETE FROM subscriptions WHERE provider=? AND match_id=? AND platform=? AND chat_id=? AND topic_id=?'
            changed = db.execute(sql, key).rowcount == 1
            if changed and not enabled:
                db.execute('DELETE FROM scores WHERE provider=? AND match_id=? AND NOT EXISTS '
                           '(SELECT 1 FROM subscriptions WHERE provider=? AND match_id=?)',
                           (provider, match_id, provider, match_id))
            return changed

    def followed_matches(self, provider, destination, limit=11):
        """Read a single transport/chat/topic; not a global subscription list."""
        with closing(self._db()) as db:
            return [r[0] for r in db.execute(
                'SELECT match_id FROM subscriptions WHERE provider=? AND platform=? '
                'AND chat_id=? AND topic_id=? ORDER BY match_id LIMIT ?',
                (provider, destination.platform, destination.chat_id, destination.topic_id, limit))]

    def watched(self):
        """Unique provider/match identities to poll regardless of fan-out."""
        with closing(self._db()) as db:
            return [tuple(r) for r in db.execute(
                'SELECT DISTINCT provider,match_id FROM subscriptions ORDER BY provider,match_id')]

    def apply_observation(self, ob, *, observed_at=None):
        """Returns enqueued delivery count. Ignore duplicate/stale observations.

        First observation is a baseline, not a score alert. Declines require an
        explicit correction; an unchanged corrected score doesn't alert again.
        Do not feed historical or live snapshots from a different provider into
        an existing identity. Joint score jumps produce one score update, not
        a guessed event count or chronology.
        """
        if any(type(n) is not int or not 0 <= n <= 2**63-1 for n in (ob.sequence, ob.home, ob.away)):
            raise ValueError('Invalid sequence or score.')
        when = int(time()) if observed_at is None else observed_at
        if type(when) is not int or not 0 <= when <= 2**63-1:
            raise ValueError('Invalid observation timestamp.')
        key = (ob.provider, ob.match_id)
        if not all(isinstance(x, str) and 0 < len(x) <= 200 for x in key):
            raise ValueError('Invalid score source identity.')
        with closing(self._db()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM subscriptions WHERE provider=? AND match_id=?', key).fetchone():
                return 0
            row = db.execute('SELECT seq, home, away FROM scores WHERE provider=? AND match_id=?', key).fetchone()
            if row and (ob.sequence <= row['seq'] or
                        ((ob.home < row['home'] or ob.away < row['away']) and ob.correction is not True)):
                return 0
            db.execute('INSERT INTO scores VALUES(?,?,?,?,?) ON CONFLICT(provider,match_id) '
                       'DO UPDATE SET seq=excluded.seq, home=excluded.home, away=excluded.away',
                       (*key, ob.sequence, ob.home, ob.away))
            if not row or (row['home'], row['away']) == (ob.home, ob.away):
                return 0
            kind = 'correction' if ob.correction else 'score_update'
            return db.execute(
                'INSERT INTO notice(sub,seq,home,away,kind,observed_at) SELECT id,?,?,?,?,? FROM subscriptions '
                'WHERE provider=? AND match_id=?', (ob.sequence, ob.home, ob.away, kind, when, *key)).rowcount

    def openligadb_subscriber_cutoff(self):
        """Capture the extant subscription IDs before a provider download."""
        with closing(self._db()) as db:
            return db.execute("SELECT coalesce(max(id), 0) FROM subscriptions "
                              "WHERE provider='openligadb'").fetchone()[0]

    def enqueue_openligadb_final(self, match_id, sequence, score, cutoff, observed_at):
        """Record one authoritative unfinished-to-final transition and its eligible fanout."""
        with closing(self._db()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("CREATE TABLE IF NOT EXISTS openligadb_final_receipts "
                       "(match_id TEXT PRIMARY KEY NOT NULL)")
            prior = db.execute("SELECT seq, home, away FROM scores "
                               "WHERE provider='openligadb' AND match_id=?", (match_id,)).fetchone()
            # Upgraded databases may already have a score baseline. Never
            # move its version backwards or treat a decline as an amendment.
            if prior and (sequence <= prior["seq"] or score[0] < prior["home"]
                         or score[1] < prior["away"]):
                return 0
            first = db.execute("INSERT OR IGNORE INTO openligadb_final_receipts VALUES (?)",
                               (match_id,)).rowcount
            # Consume this version in the legacy score path in the same
            # transaction, even when every eligible recipient opted out.
            db.execute("INSERT INTO scores VALUES('openligadb',?,?,?,?) "
                       "ON CONFLICT(provider,match_id) DO UPDATE SET "
                       "seq=excluded.seq, home=excluded.home, away=excluded.away",
                       (match_id, sequence, *score))
            if not first:
                return 0
            return db.execute(
                "INSERT OR IGNORE INTO notice(sub,seq,home,away,kind,observed_at) "
                "SELECT id,?,?,?,'fulltime',? FROM subscriptions "
                "WHERE provider='openligadb' AND match_id=? AND id<=?",
                (sequence, *score, observed_at, match_id, cutoff)).rowcount

    def claim(self, now, lease_seconds=60, *, platform=None, max_age=None, allowed_chats=None):
        """Lease oldest sendable row. Delivery is at-least-once, not exactly once.

        A crashed transport can leave ambiguous sends. Integrators should use
        the stable notice id as an idempotency key when supported. Use explicit
        timeouts shorter than leases and do not claim more than you can send.
        When set, platform limits both leases and pruning to that transport.
        max_age opts into dropping unknown-age or expired rows (not active leases).
        """
        if type(lease_seconds) is not int or lease_seconds <= 0:
            raise ValueError('A positive lease duration is required.')
        if platform is not None and (not isinstance(platform, str) or not 0 < len(platform) <= 200):
            raise ValueError('Invalid platform.')
        if max_age is not None and (type(max_age) is not int or max_age <= 0 or platform is None
                                    or type(now) is not int or now < 0):
            raise ValueError('Expiry requires a platform and a nonnegative clock.')
        if allowed_chats is not None and (platform is None or not isinstance(allowed_chats, tuple)
                or not 1 <= len(allowed_chats) <= 100
                or any(not isinstance(chat, str) or not 0 < len(chat) <= 200 for chat in allowed_chats)):
            raise ValueError('An exact, bounded chat allowlist requires a platform.')
        platform_filter = '' if platform is None else 'AND s.platform=?'
        args = () if platform is None else (platform,)
        if allowed_chats is not None:
            fields = ','.join('?' for _ in allowed_chats)
            platform_filter += f" AND s.chat_id IN ({fields}) AND s.topic_id=''"
            args += allowed_chats

        with closing(self._db()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            if max_age is not None:
                db.execute(f"""
                    DELETE FROM notice WHERE (lease_until IS NULL OR lease_until <= ?)
                      AND (observed_at IS NULL OR observed_at < ?)
                      AND sub IN (SELECT s.id FROM subscriptions s WHERE 1=1 {platform_filter})
                """, (now, now - max_age, *args))
            row = db.execute(f"""
                SELECT n.id, n.seq, n.home, n.away, n.kind, n.observed_at, s.provider, s.match_id,
                       s.platform, s.chat_id, s.topic_id
                FROM notice n JOIN subscriptions s ON s.id=n.sub
                WHERE (n.lease_until IS NULL OR n.lease_until <= ?) {platform_filter}
                  AND NOT EXISTS (SELECT 1 FROM notice earlier
                                  WHERE earlier.sub=n.sub AND earlier.id<n.id)
                ORDER BY n.id LIMIT 1
            """, (now, *args)).fetchone()
            if row is None:
                return None
            token = uuid4().hex
            db.execute('UPDATE notice SET lease_until=?, receipt=? WHERE id=?',
                       (now + lease_seconds, token, row['id']))
            return {**row, 'receipt': token}

    def ack(self, notice_id, receipt):
        """Acknowledge after successful delivery or discard after known terminal failure."""
        if not isinstance(receipt, str) or not receipt:
            return False
        with closing(self._db()) as db, db:
            return db.execute('DELETE FROM notice WHERE id=? AND receipt=?',
                              (notice_id, receipt)).rowcount == 1
