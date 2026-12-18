# Editorial archive cards (opt-in)

For a completed result selected by the unchanged [archive result command](ARCHIVE-RESULT-CARD.md), add
`--style editorial-dark` or `--style editorial-light` to the same SVG command.
For example:

```sh
python3 -m graphics.archive_result --data /private/openfootball-season.json \
  --source "OpenFootball archive" --date 2024-08-16 \
  --home "Manchester United FC" --away "Fulham FC" \
  --style editorial-dark > united-fulham-editorial.svg
```

The opt-in design uses the compact full-time master: score first, strong club
labels, restrained pitch markings, and visible source/mode. It does not enrich
the archive with player names, events, or crests. At 0–0 it says the game was goalless at full time; an archive with a nonzero score but no scorer evidence says scorers
are unavailable. The accessible SVG title retains complete club names even
if visual labels need to wrap or shorten. The normal text and JSON formats are
unchanged, as are default graphics, MCP, alert delivery, and the existing
exact-name, case-insensitive archive selection rules.

This style reads the versioned design tokens and the reviewed outlined GitBall
wordmark from the checkout. Manrope and Barlow Condensed are preferred local
fonts when installed; no fonts or photos are fetched. For release-art approval
inspect the same local font configuration documented in [design preview](DESIGN-PREVIEW.md).
The SVG is standalone vector text/artwork except for local font lookup. A
fallback-font export is not a brand sign-off, and a static SVG/PNG review does
not qualify any messaging platform.

## Rendered archive examples

- [Liverpool 4–2 AFC Bournemouth](../design/previews/liverpool-bournemouth-editorial-dark.svg),
  August 15, 2025, compact dark.
- [Aston Villa 0–0 Newcastle United](../design/previews/villa-newcastle-editorial-light.svg),
  August 16, 2025, compact light.

Both are recorded full-time results selected by the CLI from the operator’s
OpenFootball 2025/26 archive. The two cards do not include scores or events
beyond those supported by the selected records. Inkscape 1.4 with installed
Manrope and Barlow Condensed rendered the SVGs at 320×336 and 390×410 for review.
The underlying archive is not bundled here.
