# GitBall graphics

Source-labelled match, matchday and standings cards, designed for compact chat previews. No fonts, images, scripts or API calls are loaded by the SVG. No photos or club crests are bundled.

| Final score | Fixture | Matchday | Standings |
| --- | --- | --- | --- |
| [Historical result](samples/historical-result.svg) | [Synthetic fixture](samples/demo-fixture.svg) | [Synthetic schedule](samples/demo-matchday.svg) | [Synthetic table](samples/demo-standings.svg) |

The historical card uses the [OpenFootball 2024/25 dataset at commit `2545208`](https://github.com/openfootball/football.json/blob/254520874b77d916d77ce64888e7889963b4efc6/2024-25/en.1.json), Matchday 38, after trimming the team display names' “FC” suffix. The other cards use invented teams and are labelled **Demo · Synthetic**. None represents live coverage.

## Render offline

Python 3.10+, standard library only:

```sh
python3 -m graphics.cards graphics/samples/historical-result.json --output /tmp/gitball-result.svg
```

For chat platforms that prefer images over SVG, rasterize on an isolated operator machine with an existing SVG renderer, for example:

```sh
inkscape /tmp/gitball-result.svg --export-width=750 --export-filename=/tmp/gitball-result.png
```

Use only SVG created by GitBall; don't pass arbitrary retrieved SVG to a converter. Check host media size limits and send meaningful alternate text with any raster image. No WhatsApp media is sent by this module.

## Reuse the renderer

```python
from graphics.cards import render_card

svg = render_card({
    "kind": "match",
    "competition": "Test Football League",
    "date": "2026-12-17",
    "data_mode": "synthetic",
    "source": "Example match",
    "match": {"home": "Home FC", "away": "Away FC", "score": [2, 1]},
})
```

- A match without a score is a fixture. Supply the display timezone in `kickoff`, e.g. `20:00 WAT`, or omit it for “Time unconfirmed”. A score is the full-time score; use it only when the source reports a completed result.
- `matchday` takes 1–6 `matches` for the given date. `standings` takes 1–8 `standings` rows in their independently established order, with `team`, `played`, `goal_difference` and `points`. `first_rank` (default 1) makes a later page explicit. The renderer neither calculates standings nor applies competition tie-breaks or sanctions.
- `data_mode` is `historical`, `synthetic`, or `snapshot`. Snapshots require an offset-aware ISO timestamp in `observed_at` and say “Not live”. The operator must verify source rights, status, coverage and freshness independently. Lineups, cards, goals and transfers aren't inferred.
- Inputs are bounded; text is escaped and long visible names are shortened on the artwork while preserved in the SVG's accessible description. Cache exact SVG bytes by a hash if useful. Don't treat SVG availability as proof that a particular chat client can display it inline.
