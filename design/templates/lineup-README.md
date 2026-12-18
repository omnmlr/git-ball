# Lineup master · Starting XI

This isolated preview generator is a candidate under the GitBall design system, not a live, broadcast or consumer-client result. One lineup uses one 1080 × 1350 canvas and a distinct composition for a known formation versus an unpositioned roster. The previews below are first-round composition studies. The original preview command now delegates to the opt-in [starting-XI renderer](../../docs/EDITORIAL-LINEUP.md), which uses the outlined GitBall wordmark.

| Candidate | Dark | Light |
|---|---|---|
| Demo with a 4‑3‑3 and explicit rows | [320px](../previews/lineup-pitch-dark-320.png) · [editable output](../previews/lineup-pitch-dark.svg) | [390px](../previews/lineup-pitch-light-390.png) |
| Demo with no formation | [390px](../previews/lineup-roster-dark-390.png) | [320px](../previews/lineup-roster-light-320.png) · [editable output](../previews/lineup-roster-light.svg) |

Both demo clubs and their players are fictional. A masthead Demo badge stays visible if an app crops the footer. The roster adds extra breathing room after wrapped names without increasing the card size. The renderer reads a local JSON file. It doesn't fetch, infer, or certify lineups. A known lineup needs exactly 11 unique shirt numbers; a confirmed schematic has an explicit formation source and trusted rows ordered goalkeeper first (row 0), then defensive to attacking. Within each supplied row, order is left to right. If the formation is not verified, the flat roster ignores any positional hints. Never use a presumed formation to fill unknown source data.

```sh
python3 design/templates/lineup-master.py design/templates/lineup-pitch-demo.json --theme dark > lineup.svg
inkscape lineup.svg --export-width=320 --export-filename=lineup.png
python3 design/templates/lineup-master.py design/templates/lineup-roster-demo.json --text
```

The full names and source are preserved in SVG descriptions and [pitch text](../previews/lineup-pitch.txt) / [roster text](../previews/lineup-roster.txt). An initial 320px render exposed names colliding; the reviewed draft wraps names by lane width and exposes the full name through text fallback even where a pitch label must be shortened. Actual PNG previews use Inkscape 1.4 and local Barlow Condensed/Inter families; fonts are not bundled, and a renderer without them uses the stack fallback. PNGs are the rendered evidence, not tests of WhatsApp image recompression or physical-device behavior.
