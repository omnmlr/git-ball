# Editorial goal graphics (offline opt-in)

Create a review graphic only from explicit, authorized event evidence. These
shipped commands use **fictional** examples:

```sh
python3 -m graphics.editorial_goal graphics/samples/editorial-goal-timed.json --theme dark > goal-dark.svg
python3 -m graphics.editorial_goal graphics/samples/editorial-goal-unknown.json --theme light > goal-light.svg
python3 -m graphics.editorial_goal graphics/samples/editorial-goal-timed.json --format text
```

The payload identifies one fixture by provider and match ID, names the clubs and
competition, gives a source label and data mode (`synthetic` or
`historical`), and supplies its contiguous event evidence plus
`target_sequence`. The existing event ledger checks the timeline and the
home/away score after each explicit event. The command uses a disposable local
SQLite file for those checks, not a production ledger. Include all corrections
known to the operator: a target overturned in its supplied stream is not drawn.
Without an explicit goal, merely changing a score cannot generate an alert or
graphic. It is still the operator’s responsibility to supply a complete and
authorized record.

Optional `details` explicitly bind the same provider, match ID, sequence, and
source reference. An operator can include a sourced scorer and/or football
minute such as `67` or `90+8`. No minute is guessed from wall-clock timestamps,
and a missing scorer is shown as unavailable. The accessible description and
text version include the detailed evidence and its reference; the image uses a
compact source line and *Not live*. A score after a goal is not a final result.

These are local design exports using trusted design tokens and the canonical
Relay wordmark. Legacy rendering, match-event ingestion, public endpoints, MCP
and message sending are unchanged. See [local artwork review](DESIGN-PREVIEW.md)
for inspecting PNGs with correctly resolved local fonts at 320 and 390 px.

The [dark timed/scorer example](../design/previews/editorial-goal-timed-dark.svg)
and the [light missing-detail example](../design/previews/editorial-goal-unknown-light.svg)
are editable SVG outputs from these exact fixtures. Both were rendered with
Inkscape 1.4 at 320×373 and 390×455 and inspected at 320 px. They do not
establish live coverage, a real goal, or rendering inside a messaging app.
