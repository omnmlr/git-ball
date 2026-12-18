# Relay archive studies

Two editable compositions extend the chosen [full-time Relay card](fulltime-reference-dark.svg), not the earlier flat presentation. The Relay outline, subtle diagonal violet field, quiet context corner, numerals, and plain footer carry across. Light variants keep the same geometry and use paper violet rather than full saturation. No existing renderer, transport, MCP widget, or default template changes.

| Graphic | Dark master | Light master |
| --- | --- | --- |
| League table | [SVG](relay-standings-dark.svg) · [320px PNG](../previews/relay-standings-dark-320.png) | [SVG](relay-standings-light.svg) · [390px PNG](../previews/relay-standings-light-390.png) |
| Player comparison | [SVG](relay-comparison-dark.svg) · [320px PNG](../previews/relay-comparison-dark-320.png) | [SVG](relay-comparison-light.svg) · [390px PNG](../previews/relay-comparison-light-390.png) |

The Premier League table is the reconstructed top five from the same [OpenFootball archive already used in the standings study](../references/standings-and-comparison.md#inputs-and-evidence), not official adjustments. The comparison uses the existing [operator-verified Wyscout rollup and optional fan headings](../../graphics/PLAYER-CARD.md#fan-friendly-headings-opt-in): Lionel Messi 18 shots and 1 goal, Cristiano Ronaldo 21 and 4. Shots include published free-kick-shot and in-match penalty event types; shootout attempts and own goals are excluded from the applicable counts. The labels do not imply official totals, all competitions, or current form. Assists are omitted because the archive and FIFA do not always agree. Each bar is scaled only to the largest value within its own row; exact counts are printed.

Wyscout data via Pappalardo & Massucco, [Soccer match event dataset](https://doi.org/10.6084/m9.figshare.c.4415000.v5), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). These are derived archive counts with no third-party artwork. Accessible SVG descriptions retain the essential values and source qualifications.

To regenerate a PNG, use Inkscape with a licensed local Inter family or the fallback specified in the SVG:

    inkscape design/templates/relay-standings-dark.svg --export-width=320 --export-filename=standings-320.png

The two listed device widths were examined across the two styles. These are static rendered proofs only, not platform compression or consumer-app tests.
