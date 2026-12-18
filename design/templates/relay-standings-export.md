# Generate archived standings artwork

Render the first five rows of the same source-calendar snapshot table used
by GitBall's `compute_standings`. It retains the Relay masthead and diagonal
canvas from the [archive studies](relay-archive-studies.md). This is an
optional operator-local command. No consumer route, default, data provider,
or widget is changed.

```sh
python3 -m graphics.standings_card --data ~/archives/en.1.json \
  --source "OpenFootball · EPL 2024/25" --competition "Premier League · 2024/25" \
  --through 2025-05-25 --source-zone Europe/London --as-of 2025-06-01T00:00:00Z > table.svg
```

Add `--theme light` for paper violet or `--format text` to use the same
top-five rows, with full names, source and context, without an image. The title, source and clubs
wrap to two lines where space allows; a label that does not fit fails the
visual export with a prompt for text, instead of silently shortening the
label or leaking uncited numbers. The optional text shows the full authored
source label, which should be from a trusted approved operator archive.
Indicate illustrative fixtures with `--synthetic`.

The result preserves the existing snapshot ranking and its tied ranks,
shows an effective source-calendar cutoff rather than a server or viewer
date, and does not imply official deductions or current scores. If requested
through a date later than the replay clock, the text discloses the clipped
cutoff. An entirely unscored or conflicting period does not produce a card.
For a partially conflicting snapshot, the card shows the exclusion count.
The accessible SVG description contains the same long-form evidence as
the text export. This command does not verify a sports source or contact it.

Real generated examples: [dark, 320 px](../previews/relay-standings-live-input-dark-320.png)
and [light, 390 px](../previews/relay-standings-live-input-light-390.png).
The dated archive used 380 Premier League scores from 2024/25; 84, 74, 71,
69 and 66 points are a reconstructed table. These are ordinary Inkscape
renders, not a consumer-client test.
