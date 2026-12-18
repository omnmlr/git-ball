# Render master artwork for review

The preview path is separate from score queries, alerts and the existing match
card used by MCP. Run it manually from a checkout containing the proposed SVG
master. Nothing is uploaded, served or activated by this command.

```sh
python3 -m graphics.design_preview fulltime-dark.svg --width 320 --output /tmp/fulltime-320.png
python3 -m graphics.design_preview fulltime-dark.svg --width 390 --output /tmp/fulltime-390.png
```

Use the actual master filename from `design/templates/`. Existing output files
are not overwritten. 720 px is also available for a source-size review. This
process needs a trusted local Inkscape and a writable temporary directory. Record
the Inkscape version and resolved local fonts with the reviewed previews, for
example `inkscape --version`, `fc-match Manrope` and
`fc-match 'Barlow Condensed:style=Bold'`. Match the fonts named by the SVG and
obtain them under their applicable licenses. Do not silently treat a font
fallback as the signed-off artwork; editable SVG remains authoritative.

Open the PNGs at 100% and inspect the two phone sizes independently. Check the
headline focal point, name wrapping, score spacing, significant data and small
caption, and whether the crest-free layout still looks intentional. Compare
dark/light, long names, and single-/double-digit scores. These exports validate
static art at defined pixel sizes, not display behavior in a messaging or
assistant app. Do not present synthetic examples as real results or remove
material qualifications from ordinary fan captions.

The exporter accepts GitBall's static design subset, not arbitrary SVG uploads.
Master files must have explicit numeric size, a matching viewBox, presentation
attributes (no CSS stylesheets), text or vector elements, and only `url(#id)`
paint/clip references. Export reviewed masters only from a trusted checkout;
this assistant/operator tool is not an SVG sanitizer or a public renderer.
