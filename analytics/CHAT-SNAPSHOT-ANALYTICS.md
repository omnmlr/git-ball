# Snapshot football tables and form in chats

The shared GitBall messaging gateway handles these requests directly. No AI model,
provider token or new configuration is required:

- `/table` or “Show me the league table”.
- “Abeg, show table?” for the same snapshot table.
- `/table 2025-05-25` for an earlier cutoff date in the source's time zone.
- `/form Arsenal` or “Show form for Arsenal?” for up to five recorded results.
  Use the configured data's full club name if an abbreviation is ambiguous.

These commands apply to the one season/competition in the configured `data`
snapshot. They never change leagues based on a name in the chat. The
competition label comes from optional `competition`, the snapshot's name,
or a generic label; the configured `source` is displayed separately. For
self-hosting, point `data` at an authorized single-competition snapshot and
use a clear source and season label. Existing configs continue to work.

Tables show up to eight rows, with points, goal difference and matches played.
The table is calculated from recorded scores and excludes duplicates, conflicts
and unscored fixtures. It is **not live or official** and does not apply
competition-specific deductions or tie-breaking. Form is a descriptive sample
of completed games, not a prediction. The message shows the source-date cutoff,
which is not a provider refresh time. Empty data or missing matches do not
establish that no games were played. See [snapshot report rules](SNAPSHOT-REPORTS.md).

The commands use existing gateway limits and are silent in unaddressed groups.
WhatsApp account linking and live Telegram delivery remain separate operator
steps. To rehearse without either account, run:

```sh
python3 -m unittest discover -s tests -p 'test_gateway_snapshot_analytics.py' -v
```
