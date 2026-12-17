# GitBall local preferences

Core sports queries do not need a profile. This optional SQLite store supports
favorite teams and the requested AI mode for a verified adapter identity or a
verified group. It does **not** authenticate or link accounts, verify platform
membership, authorize AI calls, collect provider keys, track match subscriptions,
or expose a web interface. No existing chat adapter enables it automatically.

## Try it with a private local demo

These POSIX commands use an isolated, operator-owned temporary directory.
Use a fresh cryptographically random key per store, kept outside the checkout.
The command-line actor and group are **synthetic local aliases**, not a login.
Do not paste production IDs or credentials into writable shell history or chats.

```sh
umask 077
prefs_dir=$(mktemp -d)
python3 -c 'import secrets,sys; open(sys.argv[1], "xb").write(secrets.token_bytes(32))' "$prefs_dir/pseudonym.key"
python3 gitball_preferences.py --database "$prefs_dir/prefs.sqlite3" \
  --key-file "$prefs_dir/pseudonym.key" --actor demo-user get
python3 gitball_preferences.py --database "$prefs_dir/prefs.sqlite3" \
  --key-file "$prefs_dir/pseudonym.key" --actor demo-user \
  set --revision new --favorite-team Enyimba --ai-mode sports-only
```

Use `export` to retrieve that local record. To correct it, use `set` with the
returned revision and the modified field(s); `--clear-favorites` clears the team
list. Use `delete --revision CURRENT_REVISION` to remove the selected record.
Commands require the latest revision so two writes based on the same earlier
record don't silently overwrite one another. Use `new` only for an intent
confirmed while the record is absent, never as an automatic retry of a failed
edit or delivery. Absence is not a retained revision or tombstone: after a
deletion, a delayed request with `new` could create a profile again. Do not
queue or replay stale preference writes; clear any outstanding write intents
on deletion and obtain fresh user intent before creating another profile.
The demo can create a separate group preference by adding global flags
`--group demo-group --group-admin` before the command. These flags simulate
operator-supplied authority and must not be exposed to public callers.

## Reuse from a trusted adapter

```python
from gitball_preferences import Actor, PreferenceStore, read_key_file

store = PreferenceStore(private_sqlite_path, read_key_file(private_key_path))
# Set these fields only from verified adapter state, never a prompt/tool argument.
actor = Actor("telegram", verified_user_id, verified_group_id, verified_group_role)
current = store.read(actor, "user")
updated = store.update(actor, "user", expected_revision=current.revision,
                       favorite_teams=["Enyimba"])
```

- Use the adapter's verified sender identity, not the group ID, for personal
  preferences. An authenticated or platform-verified group member may read the
  shared group record. Only a verified group administrator may correct,
  export or delete it. Deny group access if the adapter cannot check roles.
  Do not render a personal profile or export in a group; use a verified DM
  or operator console. Never reveal someone else's preferences to group admins.
- Data keys are purpose-separated HMACs of platform, scope and validated
  identity. The database does not contain raw user or group identifiers;
  the preference values themselves are **not encrypted**. Use a private
  POSIX directory and files inaccessible to other users, and an encrypted
  volume or backup if warranted. A fingerprint integrity check rejects an
  incorrect key. Use a new or marked GitBall preferences database; a different
  SQLite database is refused before its journal or schema can be modified.
  An incompatible key change is not identity migration; do not reuse the key
  across deployments or check it into Git.
- Favorite teams are an ordered list of up to 10 display names; this layer
  does not resolve provider IDs or aliases. AI mode defaults to
  `sports-only`. `minimal-ai` and `full-ai` are preference values only.
  Separately require authorized providers, consent, entitlement and current
  quota before any inference. Don't implicitly enable paid AI or leak a
  group message just because a preference was selected.
- Absent reads do not create profile rows. Export returns scope, favorite
  teams, mode and revision only. Deletion removes only that selected
  profile, not subscriptions, delivery logs, filesystem copies or backups.
  SQLite secure deletion is a best-effort local measure, not a guarantee
  about backups or forensic recovery. Treat backups as private and honor the
  deployment's documented retention policy.
- Reads and writes are short-lived SQLite connections with a 2.5-second
  contention bound. Writes compare revision inside a database transaction.
  On conflicts, re-read and present the newer settings; do not apply stale
  changes. Never log raw identities, key material or full preference payloads.
