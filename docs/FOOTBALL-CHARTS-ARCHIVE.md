# Import open historical football results

GitBall can turn a pinned Football Charts CSV into one local results snapshot,
including women's leagues and men's lower divisions. It calls no live or paid
feed, cannot register an account, includes no betting fields, and ships no
source dataset or generated league snapshot.

## Prepare the CSV and choose a season

The [publisher's dataset page](https://www.football-charts.com/dataset) describes
the open archive, its schema, known issues, and [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
license. Download v2026.10 via the [fixed version record](https://doi.org/10.5281/zenodo.23348754)
or the [publisher's linked static ZIP](https://www.football-charts.com/zh-cn/files/football_charts_matches_v2026.10.zip).
Extract **only** `football_charts_matches.csv` to a local working folder. The
concept DOI ending in `22295583` can point to another version. The converter
rejects newer versions, arbitrary subsets and modified rows until separately
reviewed and pinned. The commercial API's rights and latest coverage are not
the same as this archived CSV's license.

```sh
python3 import_football_charts.py --csv /path/to/football_charts_matches.csv \
  --league wgermany1 --season 2024-2025 > frauen-bundesliga-2024-25.json

python3 gitball.py --data frauen-bundesliga-2024-25.json --source-zone UTC \
  --source 'Data: Football Charts (football-charts.com), CC BY 4.0 · https://doi.org/10.5281/zenodo.23348754' \
  --ask 'Show results on 2024-11-08'
```

For German men's third-tier football, use `--league germany3 --season 2024-2025`
and save to a different file. To use a generated file in the existing local
MCP or message gateway, select it as the configured data and set its source
zone to **UTC**. Also copy its `source` and `competition` metadata into the
client or operator config. Existing tools don't infer the source zone from the
JSON metadata: leaving the existing `Europe/London` default can shift summer
kickoffs. Retain the attribution, version DOI, license and transformation
notice when sharing derived data.

## Scope and verification

- At the verified edition, `wgermany1` 2024–25 returned 132 results for 12
  clubs (Aug 30 through May 11); `germany3` 2024–25 returned 380 results for
  20 clubs (Aug 2 through May 17). The archive contains four women's
  competitions (Belgian Super League, French Division 1, Frauen-Bundesliga
  and Damallsvenskan), not the English WSL; other selections depend on the
  fixed archive. These are archive counts, not a completeness promise.
- Independently verified two records against Germany's DFB:
  [Freiburg 2–2 Bayern on Nov 8, 2024](https://datencenter.dfb.de/datencenter/google-pixel-frauen-bundesliga/google-pixel-frauen-bundesliga-2024-2025/9/sc-freiburg-bayern-muenchen-2384598)
  at 18:30 local / 17:30 UTC, and
  [1860 Munich 0–1 Saarbrücken on Aug 2, 2024](https://datencenter.dfb.de/datencenter/3-liga/2024-2025/1)
  at 19:00 local / 17:00 UTC. The conversion preserves source-reported UTC;
  timestamps are not independently qualified as a whole. For example, the
  [DFB opening match](https://datencenter.dfb.de/datencenter/google-pixel-frauen-bundesliga/google-pixel-frauen-bundesliga-2024-2025/1)
  lists Potsdam–Bayern at 17:00 local (15:00 UTC); the pinned archive says
  14:00 UTC while agreeing on the date and result. Do not use this historical
  import as a kickoff-alert source or silently correct or infer times.
- The converter accepts source date-only results without supplying midnight
  as a kickoff. It cross-checks redundant score/time fields, collapses
  duplicate rows and omits conflicting same-date, same home/away keys with
  counts. The result is a transformed archive of final scores, not an official
  standings feed, and imports neither lineups nor goal times.
- The publisher's static ZIP yielded a 9,800,279-byte CSV with SHA-256
  `08d1a0863d703550fe6e7fb1ef9faed4ea3cea95c664012373b1a1e1f159be10`.
  Its Git blob ID `dc09b888545bf3062f904f805ac3ec50d2770a90` matched
  the [publisher's Hugging Face file at its upload revision](https://huggingface.co/datasets/Damir81/football-charts-results-goal-timing/blob/58fb2c95c88635843e68639cad13d20d6f4b315d/football_charts_matches.csv).
  The publisher says its ZIP contains the Zenodo files. The direct Zenodo
  metadata and file returned HTTP 403 in the verification environment, so
  the checks establish the publisher-mirror bytes, not an independent
  byte-for-byte comparison with Zenodo.

Data: Damir Devetak / Football Charts (football-charts.com), CC BY 4.0.
GitBall changes: one-league/season filtering, field projection, duplicate and
conflict exclusion, UTC and coverage metadata.
