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

## Ask a local MCP assistant for the same card

With the [local GitBall connector](../INSTALL.md#connect-a-local-mcp-client)
already verified, ask: “Find the recorded Manchester United vs Fulham result
on 16 August 2024 and make a GitBall score card.” This example requires the
2024/25 archive configured above. The assistant should use `find_results` to
check the date and full home/away names, then call `make_result_card` with
`date`, `home`, and `away`. It cannot select another file, save a file, or send
the card. To use the chosen full-time reference layout, explicitly add
`style: "reference-dark"`. Omitting style or selecting `legacy` keeps the
original image. The caption and archive evidence are identical in either style.
This choice is available over local stdio only; the private HTTP tool contract
does not change.

Hosts supporting embedded SVG resources can present the shareable image. Other
clients can use the source-labelled `summary` in the JSON text response, even
if they do not support structured results. The embedded `gitball://` URI is a
local content identifier, not a link to open or share. To save the SVG
yourself, use the CLI above. No named consumer UI, live sport or actual message
delivery is implied.
