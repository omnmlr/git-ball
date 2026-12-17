# Check a reported transfer from local evidence

This optional **offline CLI** answers one question: does an operator's evidence
catalogue include a club announcement, only media reporting, or no exact match
for a player moving between two clubs by a given date?

```sh
python3 gitball_transfer_evidence.py \
  --records examples/transfer-evidence-synthetic.json \
  --official-host lagoon.example --reporting-host football-desk.example \
  --player "Ife Adeyemi" --from-club "Savanna FC" --to-club "Lagoon United" \
  --as-of 2025-08-15
```

**The example is fictional**, including the people, clubs, dates, and sources.
The reserved `.example` links do not represent real reporting. Use
`--as-of 2025-08-10` to see *reported only*, or `2025-08-09` for *unsupported*.
Add `--json` for structured evidence.

For actual use, create a local JSON file with the same structure and set
`synthetic` to `false` only for real, reviewed records. Keep the file and
host configuration under operator control. For each record, check the exact
player, source and destination clubs, publication date, and linked source.
Use `club_announcement` only for an explicit announcement by one of the clubs
involved; select exact verified official domains via `--official-host`.
Use `media_report` for reporting (including rumors) and an independently
trusted exact hostname via `--reporting-host`. Do not add personal details or
copy article text; record only the fact tuple, evidence type, date, and direct
HTTPS article URL. The CLI cannot verify what a page says or who controls it.
A club announcement does not certify registration and may later be withdrawn.

Names are case-insensitive exact matches, not fuzzy matches. Exact duplicate
evidence is suppressed; subsequent publications are excluded from earlier
queries. A missing record is not a false claim. The CLI never fetches links,
collects current news, sends messages, or runs an AI model; messaging and MCP
do not expose this catalogue automatically.
