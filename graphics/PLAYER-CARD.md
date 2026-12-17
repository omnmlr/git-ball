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
