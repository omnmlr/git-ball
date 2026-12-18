# Relay graphics acceptance

Run the existing isolated renderer commands together from a checkout:

```sh
python3 -m graphics.acceptance
python3 -m graphics.acceptance --raster --player-rollup /private/gitball-worldcup2018.json
```

The default builds four local synthetic exports: full time, a goal without
scorer/minute evidence, a starting XI without a verified formation, and
standings. It checks the SVG geometry and accessibility labels, the visible
team/score context, the plain text, and the full-time legacy default. The
comparison uses the exact pinned historical corpus, not a synthetic substitute.
It is explicitly skipped unless an already qualified local index is supplied.
A supplied invalid index fails the check; it is never reported as a skip.
[Build the operator rollup](../analytics/PLAYER-COMPARISON.md#compact-operator-rollup)
using the separately authorized original inputs if needed. The command does
not download anything, create a new dataset, or alter the source checksum.

`--raster` requires a trusted system-installed Inkscape and verifies actual
bounded 320 and 390 px PNG outputs from the SVG artifacts. It does not install
or launch an external service. The outputs and synthetic fixture files are
ephemeral. The JSON result states pass versus skip and the tested sizes. Use
the editable masters and visual checklist for judgement: passing this command
does not qualify visual spacing, runtime delivery, app recompression, or a
live/consumer service.
