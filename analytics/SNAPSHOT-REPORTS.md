# Snapshot tables, team form and head-to-head

Use one competition and season at a time. These tools are deterministic and need
no account, token, external model, or live endpoint.

From the repository root, retrieve the pinned historical archive using the
[existing fetch and checksum procedure](README.md). Then:

```sh
python3 football_analytics.py --data analytics/data/2024-25.json \
  --competition 'Premier League 2024/25' --through 2025-05-25 \
  --source 'OpenFootball 254520874b77d916d77ce64888e7889963b4efc6'
```

Add `--team 'Arsenal FC' --limit 5` for recent form, or add
`--opponent 'Liverpool FC'` to restrict those results to both teams. Use
club names as recorded in the data. The JSON report gives recent completed
results, home/away splits, sample and coverage counts, and the source-date cutoff.
A cutoff limits included match dates, not historical data revision knowledge.
A snapshot may be incomplete; zero rows do not prove that no games were played.

**Independent comparison.** Pinned 2024/25 data with a matching SHA-256 produced
380 games, 20 clubs and 1,115 goals. The derived top three were Liverpool (84
points, +45), Arsenal (74, +35) and Manchester City (71, +28), matching the
[league's final-day table](https://www.premierleague.com/en/news/4319859);
the total matches the [league's season summary](https://www.premierleague.com/en/news/4322001).
The two Arsenal–Liverpool games were both 2–2, matching the league reports
for [October 27](https://www.premierleague.com/en/news/4156035) and
[May 11](https://www.premierleague.com/en/news/4308620). No source was polled as
a live feed, and the match archive is not bundled with GitBall.

## Boundaries and next data priorities

- The derived table uses 3/1/0 points, then goal difference and goals scored;
  unresolved ties share a rank. Without official competition rules, administrative
  awards and deductions, this is **not an official table**. Zero-game clubs may
  be present if a scheduled fixture in scope is available.
- Within one snapshot, normalized club spellings, ordered clubs, and source date
  form the fixture key. Same-key repeats cannot inflate the table. Distinct
  known kickoffs or conflicting scores under that key are excluded and counted.
  Reordered, moved or inconsistent cross-provider fixtures still need explicit
  IDs and a validated club/fixture mapping. Don't blend feeds by name alone.
- [OpenFootball JSON](https://github.com/openfootball/football.json) provides
  public-domain fixture/results snapshots for supported leagues. It does not give
  comprehensive or verified live fixtures, player stats, lineups, or match events.
  [OpenLigaDB's ODbL terms](https://www.openligadb.de/en/license) are separate;
  keep provenance and license obligations if adding a derived database.
  [Football-Data.org coverage](https://www.football-data.org/coverage) and
  [attribution](https://www.football-data.org/documentation/faq) depend on the
  provider, and access is account/plan-gated. No live coverage was validated here.
- [OpenFootball World collected 380 NPFL fixtures for 2025/26](https://github.com/openfootball/world/pull/14)
  in Football.TXT, with RSSSF provenance. That is a promising historical import,
  not an existing GitBall feed. [RSSSF's final table](https://www.rsssf.org/tablesn/nig2026.html)
  includes point and goal deductions that a result-only reconstruction cannot
  infer. Resolve upstream terms and attribution and separately model documented
  adjustments before publishing a Nigeria feed or claiming an official table.
  [The second tier archive](https://github.com/openfootball/world/pull/17) is
  staged/grouped and credits BetExplorer; it is not a single league table, and
  no reuse right was established for that source in this change.
- [StatsBomb](https://github.com/hudl/open-data) is a candidate for selected,
  attributed historical research with event data. Review the applicable data
  agreement before adding it; do not infer player comparisons from final scores.
