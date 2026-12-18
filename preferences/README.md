# GitBall local preferences

Core sports queries do not need a profile. This optional SQLite store supports
favorite teams and the requested AI mode for a verified adapter identity or a
verified group. It does **not** authenticate or link accounts, verify platform
membership, authorize AI calls, collect provider keys, track match subscriptions,
or expose a web interface. No chat adapter enables it automatically.

## Opt-in favorites in a private WhatsApp chat

Once separately authorized and linked, the WhatsApp pilot can accept
`/favorites` to list saved teams, `/favorites Arsenal` to add one,
`/favorites export` for copyable JSON, and `/favorites clear` or
`/favorites delete` to remove all saved favorite teams. Commands are explicit.
Only teams unambiguously identified in the configured football snapshot
can be saved. Users need no separate GitBall account.

To restore a copy in a verified private chat with no saved favorite teams,
send `/favorites restore ` followed by the JSON from `/favorites export`.
All teams must match distinct names in the destination’s current snapshot;
unsupported or ambiguous lists leave the destination unchanged. The restore
never overwrites existing favorites, changes AI settings, links accounts or
imports identifiers or subscriptions. The copied list is chat text, so do
not paste it into a group or include credentials or other personal data.

Ask in the same private chat with `/myfixtures` for today's favorites
or `/myfixtures 2025-08-16` for a specific date. The digest uses the
configured viewer time zone; rows with no kickoff use their source date.
It selects only games involving a favorite, lists a game once even if
both teams are favorites, and omits conflicting observations. Optional
snapshot `observed_at` and `checked_at` timestamps require explicit UTC
offsets. The digest marks a snapshot stale if the source marks it stale
or it was last checked more than 15 minutes ago. If no valid check time
is supplied, it says so. This is a source-labelled snapshot, not live
coverage, and never sends an alert or calls a model.

Enable this **only** in a privately operated WhatsApp pilot. In the pilot's
existing private gateway config, set `favorites_config` to the absolute
path of a dedicated operator-owned JSON file (0600), in an operator-owned
directory (0700) outside the checkout and separate from the WhatsApp session.
The file accepts only two distinct basenames in that same directory:

    {"database": "favorites.sqlite3", "key_file": "pseudonym.key"}

Create the key as raw random bytes using the private local example below.
Do not reuse it for quota metering or name the database or any of its
temporary files as the key file. The preference and quota/alerts databases
must be separate. Do not commit settings, keys, database files or backups.
Remove `favorites_config` to turn off the feature; keep the key and file
private if you want to preserve the data.

Only the authorized adapter's exact addressed DM identity is used; there
is no group or cross-platform preference access, automatic profile sharing,
or AI activation. Export displays only favorite team names, not the
identifier, key, revision or AI mode. Closing a session doesn't delete the
platform's copy of chats. Delete clears favorites locally without resetting
any non-default AI preference, and does not erase platform history or backups.
The regular query quota applies to these commands. Each explicit mutation
must carry a fresh, adapter-supplied message ID and timestamp. The gateway
rejects replayed, older, and same-second mutations; if two valid commands
arrive in one second, review the list and send the desired operation again.
The private store holds pseudonymous replay receipts and an order fence
in the same transaction as the mutation, including deletion. These short-lived
records are ignored once outside the 120-second freshness window and pruned
on the next successful mutation. Only the local clock floor remains. No raw
message ID or user ID is saved in these tables. Concurrent changes
need a new explicit command after reading the updated list.

The offline Node tests pass a fake WhatsApp event through the authentic
router and gateway subprocess. They do not pair or send over WhatsApp.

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

## Optional WhatsApp requested AI mode

This setting is off by default. A self-hosting operator who already configured
the private `favorites_config` above can explicitly add
`"ai_preferences_enabled": true` to the gateway configuration. The existing
local key and database are reused; there is no model credential, provider
setup, or account linking for this setting.

In your own allowlisted, verified WhatsApp DM, use `/aimode` to check the
requested mode or `/aimode sports-only`, `/aimode minimal-ai`, or
`/aimode full-ai` to change it. The default is Sports Only. Changes leave
favorite teams intact and share the existing replay and ordering checks.
A group command or unverified identity cannot read or write private modes.
Favorite-team exports still contain only team names.

Selecting a mode only saves a private preference. It does not enable inference,
verify availability or grant provider consent. This adapter still answers
ordinary sports questions without AI, and does not accept API keys or secrets.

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
