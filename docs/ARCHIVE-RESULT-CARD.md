# Generate a result card from an archive

Use a local, authorized OpenFootball-shaped archive. No data acquisition,
network access, or account is involved. The date uses the same timezone as
the date shown by the configured MCP `find_results` tool; records without
a kickoff time keep their source date. Use the exact full team names in home
and away order. This command does not guess when the result is missing,
conflicting, unscored, or on the current day.

```sh
python3 -m graphics.archive_result --data /your/archive.json \
  --source 'OpenFootball 2024/25 archive' --competition 'Premier League' \
  --date 2024-08-16 --home 'Manchester United FC' --away 'Fulham FC' \
  > result.svg
```

Use `--format text` for a source-labelled caption, or `--format json` to
export input for the existing [PNG renderer](../graphics/README.md). Use
`--synthetic` for invented fixtures. If the archive has a known observation
timestamp, pass it via `--observed-at`; never invent one to make data look
fresh. Keep competition and source labels within 100 characters and team names
within 70 characters for the renderer. The result is not live or automatically
sent to a messaging service. Obtain any needed rights before sharing cards
from your data source.
