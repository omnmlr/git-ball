# Operator-supplied starting XI (offline opt-in)

Render one supported team from an authorized local record:

```sh
python3 -m graphics.editorial_lineup design/templates/lineup-pitch-demo.json --theme dark > starting-xi.svg
python3 -m graphics.editorial_lineup design/templates/lineup-roster-demo.json --theme light --text
```

The checked-in files are **fictional** fixtures. The original
`design/templates/lineup-master.py` invocation still works as a wrapper around
the same renderer, so the design preview and runtime cannot diverge.

Each record supplies team, opponent, competition, source, explicit `sample`
boolean, and exactly eleven starters with known, distinguishable full names
and unique numeric shirt numbers 1–99. A non-demo record also carries an
operator-supplied `source_ref` and `reuse_basis`. These are provenance fields,
not rights certification; use only records you are authorized to use. Put
only shareable provenance text in them if sharing the SVG. It is present
with full player names in its accessible description and plain-text fallback.

A formation is drawn only if the operator explicitly supplies
`formation_confirmed: true`, a `formation_source`, one supported shape and
coherent numbered rows with goalkeeper first. Order within each supplied
row determines left-to-right display only. The pitch is a labeled
*formation schematic*, not tracking data or tactical coordinates. If the
formation is absent or unverified, the exact names and shirt numbers appear
as a flat roster; unverified rows are ignored, never guessed. The renderer
rejects incomplete names/numbers, contradictory verified rows, and duplicate
JSON fields.

Everything runs locally and the SVG is marked *Not live*. It does not fetch or
certify a real starting lineup, look up players, or use club/player imagery.
No default graphic, transport, ingest or MCP behavior changes. Artistic
quality checks use correctly resolved local fonts and two phone-size raster
exports, not an actual app or device.

[Dark confirmed formation](../design/previews/editorial-lineup-pitch-dark.svg)
and [light unpositioned roster](../design/previews/editorial-lineup-roster-light.svg)
are actual editable outputs of the two fictional fixtures. The dark ground echoes the accepted full-time reference; subtle diagonal marks only appear inside a confirmed schematic. Inkscape 1.4
rendered 320×400 and 390×487 previews; visual inspection is separate from
service qualification. The examples do not represent real teams or players.
