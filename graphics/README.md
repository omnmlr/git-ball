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

## Optional PNG for messaging

This [360 px historical preview](samples/historical-result-mobile.png) was exported with Inkscape 1.4:

![Historical OpenFootball Premier League result: Tottenham Hotspur 1–4 Brighton & Hove Albion, 25 May 2025.](samples/historical-result-mobile.png)

Use an existing trusted local Inkscape installation. No install or download occurs at runtime:

```sh
python3 -m graphics.png graphics/samples/historical-result.json \
  --width 360 --output /tmp/gitball-result.png
```

The exporter accepts the card JSON, not a caller-supplied SVG. It runs a fixed
argument list without a shell in a private temporary directory and limits width
(360–1080 px, default 750), render time (12 seconds) and PNG bytes (3 MiB).
It checks the output signature and dimensions before writing the result. If the
system renderer is absent, use the SVG or specify the absolute path of your
trusted installation with `--inkscape`. PNG pixels can differ by Inkscape version
and installed fonts; SVG generation is independent of Inkscape.

Use `from graphics.png import render_png` for operator-local integrations. The
render path is synchronous; hosted adapters should run it in a bounded queue,
enforce quotas, and cache by normalized inputs, size, and renderer version.
Check host media limits and send meaningful alternate text or a caption with
the raster image. No WhatsApp media is sent by this module.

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

## Opt-in recorded goal card

The [dark timed preview at 390 px](../design/previews/goal-reference-timed-dark-390.png)
and [light missing-detail preview at 320 px](../design/previews/goal-reference-unknown-light-320.png)
use the accepted full-time family's Relay masthead, diagonal field and spare
score hierarchy. Both previews are explicitly fictional. To reproduce one:

```sh
python3 -m graphics.editorial_goal design/fixtures/editorial-goal-timed.json \
  --style reference --theme dark > /tmp/gitball-recorded-goal.svg
```

The Goal style still requires an explicit coherent replay, not a score change.
An overturned target is rejected. Supply a scorer or minute only as evidence
bound to that exact event; otherwise the card shows no inferred minute and says
the scorer is unavailable. The score is **after that event**, not full time.
The source-labelled text caption and default editorial style do not change.
No graphics are sent or made live by this CLI.

## From a football archive

[Select an exact recorded result](../docs/ARCHIVE-RESULT-CARD.md) and generate its SVG directly, without hand-assembling renderer JSON. A source-labelled text fallback is also available.
