# Where to watch

GitBall can recommend a viewing link only when an operator has reviewed a
broadcaster's official schedule or a league announcement for the **exact match
and country**. Check redirect destinations, territory and package requirements
in your browser before entering the link. List a legal broadcaster or an
authoritative listing, never an unauthorized stream. Put a short qualifier
such as “paid sports package” or “free to air” in the displayed service name
when verified. Don't use account-specific, signed or credential-bearing links.

## Manage the file locally

Copy `viewing-registry.json` to an operator-owned directory and point your
local gateway configuration's `viewing_registry` field at that file. Give the
reader permission only as needed; do not make it group- or world-writable.
This command works at the repository root on a POSIX host with Python 3.10+:

```sh
private=$(mktemp -d)
cp examples/viewing-registry.json "$private/viewing.json"
chmod 600 "$private/viewing.json"
python3 -m gitball_viewing_registry --registry "$private/viewing.json" validate
```

Mutating commands are **previews by default**. To write, repeat the exact
command with `--apply --expect REVISION`, substituting the `revision` shown
in the preview. If someone changed the file since your preview, the write
fails rather than silently overwriting their change. A same-directory atomic
replacement keeps readers from observing partial JSON. Don't manually edit
the file concurrently with the operator tool. Keep an operator-only backup
if you need to roll back a batch.

Example addressing **reserved domains and a synthetic match only**; do not
activate the sample on a real deployment:

```sh
# Preview exact host approval; repeat with --apply --expect REVISION to add it.
python3 -m gitball_viewing_registry --registry "$private/viewing.json" \
  approve-host watch.example

# After test-only approval above, preview this listing; apply as before.
python3 -m gitball_viewing_registry --registry "$private/viewing.json" \
  --at 2026-12-01T19:00:00Z add synthetic-42 NG 'Example service · package required' \
  --watch-url https://watch.example/match/42 \
  --source-url https://watch.example/schedule/42 \
  --verified-at 2026-12-01T15:00:00Z --expires-at 2026-12-02T23:00:00Z
```

Use `update FIXTURE COUNTRY SERVICE` to correct links or extend review
windows; changing a URL or expiry requires a newer `--verified-at`.
Use `disable FIXTURE COUNTRY SERVICE` to suppress a row without deleting
its source or timestamps. `update ... --enable` requires a newer review
timestamp. The identifying tuple is exact; to rename a service, disable
the old row and add the new one. Existing records without an `enabled`
field are still enabled. An entry is eligible only from `verified_at`
until (not including) `expires_at`.

`validate` reports source, timestamps and current eligibility of each entry.
Use `--at` only for historical rehearsals or examining a review window.
The tool checks URL syntax, exact host approval and timestamps; it **does
not fetch or follow links**, establish stream availability, check login or
cross-check broadcaster rights automatically. Scheduled rights and redirects
may change after review, so use short review windows. Disable doubtful rows.

### Find listings that need operator review

Run the read-only audit before a matchday or during a regular review:

```sh
python3 -m gitball_viewing_registry --registry "$private/viewing.json" \
  audit --country NG --horizon-hours 48
```

This groups the reviewed registry rows by local eligibility and lists expired
entries and active entries that expire within the horizon, including at the
exact horizon boundary. Disabled and not-yet-reviewed rows are counted
separately. It also flags legacy/manual fixture codes that cannot be used
with `/watch`. Omit the country filter to audit the whole registry. The
report contains fixture codes and service labels, not the dedicated watch or source URL
fields. Treat operator-supplied fixture codes and labels as private until reviewed
for sharing: they are not redacted and could themselves contain links or sensitive
text. The command creates no lock or changes. It does not contact any directory
or verify streaming rights. A zero count does not mean coverage is complete:
the audit cannot tell which fixtures ought to have a broadcaster or whether an
existing broadcaster link is still available. Use `validate` privately to
inspect the full source and URL fields and review them manually.

## Chat behavior

Ask `/watch FIXTURE_ID NG` using the fixture ID issued by the configured
provider and your country. Only verified, enabled links for that exact
fixture and territory are shown, with the source reference. Missing,
disabled, future, and expired records do not produce viewing links.
