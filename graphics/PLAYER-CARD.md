# Historical player comparison card

Render a verified 2018 archive comparison as a shareable SVG or concise text.
First build the [operator-local rollup](../analytics/PLAYER-COMPARISON.md#compact-operator-rollup)
from the pinned sources. The rollup and real output do not need to be copied
into GitBall or uploaded to another service.

```sh
python3 -m graphics.player_card --player-rollup /private/gitball-worldcup2018.json \
  "L. Messi" "Cristiano Ronaldo" "H. Kane" "L. Modrić" > comparison.svg
python3 -m graphics.player_card --player-rollup /private/gitball-worldcup2018.json \
  --format text "L. Messi" "Cristiano Ronaldo"
```

A local caller with a trusted `compare_players` response can pass its
`structuredContent` unchanged to `graphics.player_card.render_player_card` or
`comparison_text`. The helpers validate archive scope, attribution and numeric
fields but cannot authenticate arbitrary caller-provided data. Do not relabel
unverified statistics or accept an index path from chat.

The card is stacked for two to four players, with the tournament/year,
historic status, archive labels, and visible CC BY credit. The SVG's accessible
description and the plain-text alternative include the full sourced names and
reuse details. Counts reflect tagged in-match actions, not official totals,
per-90 metrics, xG, current form or live data. Missing statistics fail closed
rather than becoming zero. Keep the included attribution and license when
sharing. No photo, club crest, web font, network request or PNG dependency is
needed.

Real historical two- and four-player SVGs generated separately from the local
CLI and from exact MCP SDK responses were byte-identical. A local Chromium
rehearsal at 320 and 390 CSS pixels checked both row counts and verified no
text overflow or overlap on those examples. This is local layout evidence,
not actual WhatsApp sharing or consumer assistant qualification.

## Fan-friendly headings (opt in)

Use `--presentation fan` with `--format svg` or `--format text`. The
same option is available as `presentation="fan"` on the local helpers.
The default output and MCP report schema do not change.

- **Shots** are shot events plus tagged free-kick shots and in-match
  penalty attempts (not shots on target). A penalty shootout is excluded.
- **Goals** are Wyscout's recorded in-match goals, excluding own goals
  and shootouts. These are not the official tournament totals.
- **Assists** are deliberately absent. The archive has one Messi assist
  tag, while [FIFA's France–Argentina recap](https://inside.fifa.com/tournaments/mens/worldcup/2018russia/news/worldcupathome-france-argentina-russia-2018-3070044)
  describes two. Neither is silently substituted for the other. Official
  assists would need a separately qualified, consistently defined source
  that covers every player in the comparison and permits redistribution.

Keep the visible Wyscout scope and CC BY credit with the card. Use the
accompanying text for the full attribution and metric definitions, including
[Pappalardo & Massucco's archive](https://doi.org/10.6084/m9.figshare.c.4415000.v5);
the underlying values are unchanged. Both versions remain historical and
offline. See the [source method and pins](../analytics/PLAYER-COMPARISON.md#what-the-numbers-mean).

## Paired Relay artwork (opt in)

For two players, choose `--presentation relay-dark` or `--presentation relay-light`.
This puts the same qualified historical shots and goals into the
[Relay comparison layout](../design/templates/relay-archive-studies.md), without
changing the default card or MCP. A long name wraps without shortening; if
the complete name cannot fit two lines, the graphic is not exported. Select
`--format text` with the same presentation for the complete two-player evidence
and attribution. The compared figures are Wyscout's recorded actions, not
official totals. No assists, per-90, inferred shooting accuracy or percentages
of total are reported; each pair of bars compares counts within only its row.

```sh
python3 -m graphics.player_card --player-rollup /private/gitball-worldcup2018.json \
  --presentation relay-dark "L. Messi" "Cristiano Ronaldo" > comparison.svg
```

Example derived from the operator-verified World Cup rollup:
[dark 320 px](../design/previews/relay-player-rollup-dark-320.png) and
[light 390 px](../design/previews/relay-player-rollup-light-390.png).
These static renders do not verify an interactive or messaging client.
