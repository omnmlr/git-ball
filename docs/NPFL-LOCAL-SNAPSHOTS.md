# Local NPFL snapshots

GitBall can read an operator-supplied Nigeria Premier Football League snapshot
without a key, subscription or network connection. This is a **local import**,
not an NPFL partnership, free data API, verified live feed or official table.

## Data provenance and reuse

- The league's [fixtures/results page](https://npfl.com.ng/fixtures-results/)
  and [competition table](https://npfl.com.ng/table/2025-26/) are useful primary
  evidence. Their public visibility isn't evidence of permission to ingest and
  republish the full database. No supported bulk API or blanket redistribution
  permission was established in this review.
- OpenFootball World's [2025/26 NPFL data contribution](https://github.com/openfootball/world/pull/14)
  credits [Karel Stokkermans / RSSSF](https://rsssf.org/tablesn/nig2026.html).
  The underlying RSSSF page asserts copyright and permits copying that
  specific document with author acknowledgment. This is **not** a public-domain
  dedication; do not assume it covers every revised or derived database,
  mirroring conditions, ongoing access, or other Nigerian competitions. Retain
  the author, publisher and source link and confirm the intended use before
  importing from or publishing a derivative of that collection. GitBall does
  not fetch, parse or redistribute that Football.TXT file.
- Prepare an authorized CSV from data you may lawfully use locally, such as your
  own recorded scores or a copy whose provider expressly permits your intended
  use. Record the edition, source, rights and attribution separately. Before
  moving it into a public bot or service, establish redistribution rights for
  that precise use. For authorization not already available, obtain it via a
  source's official channel only with the operator's prior approval. No source
  was contacted and no full NPFL season ships with this tool.

## CSV schema and local rehearsal

One UTF-8 local file, one season. A season uses four digits on both sides, e.g.
`2025-2026`. Provide one current record per matchday and ordered club pair.
Dates and optional kickoffs are local Nigeria time (Africa/Lagos / WAT).
Blank time means unknown; the converter does not make up a kickoff. This
example is **synthetic**, not a league record:

```csv
round,date,kickoff_wat,home,away,status,home_goals,away_goals
1,2025-08-22,16:00,Example Home,Example Away,final,2,1
1,2025-08-23,,Example Third,Example Fourth,scheduled,,
2,2025-08-30,,Example Away,Example Third,postponed,,
```

```sh
python3 import_npfl.py --authorized-local-data --csv /private/operator-snapshot.csv \
  --season 2025-2026 --source 'Operator archive, edition 1' > /private/npfl.json

python3 gitball.py --data /private/npfl.json --source-zone Africa/Lagos \
  --source 'Operator archive, edition 1' --ask 'Show results on 2025-08-22'
```

Use the generated file with the existing local data reader; copy its source
label, competition and **Africa/Lagos** source zone into the client or gateway
config. The optional `--source-url` is a public HTTPS citation, never a secret
or credential-bearing link. No authentication is implied by the
`--authorized-local-data` acknowledgment. Keep input and output outside Git.

- Supported rows are `final` with two regular-time goal totals or
  `scheduled` with score fields blank. For `postponed`, `abandoned`,
  `cancelled` and `awarded` rows, leave scores blank; they are counted in
  provenance, not presented to the existing reader as matches. Supply the
  updated record in place when an operator resolves a reschedule.
- Exact repeats count once. Conflicting round, date, score or disposition
  observations are excluded, with counts; correct the source file instead of
  guessing. Output identifies the input by SHA-256 and shows what was retained
  or omitted. Missing fixtures do not imply they never happened.
- Shoot-out scores, forfeits, administrative goals, deductions, penalties and
  official tie-breakers are not imported. Derived calculations are not
  official standings. The [official 2025/26 NPFL table](https://npfl.com.ng/table/2025-26/)
  itself notes goals and points deducted from Kano Pillars and Kwara United;
  a score-only reconstruction cannot infer those adjustments.

**Verification:** Independently checked the [league's May 24, 2026 report](https://npfl.com.ng/2026/05/24/rangers-claim-ninth-title-remo-stars-el-kanemi-relegated/):
Ikorodu City 1–2 Rangers International on Matchday 38. A temporary,
operator-entered copy of that single match fact (not a data download)
was imported and queried locally. That is not a full-season feed or source
rights qualification.
