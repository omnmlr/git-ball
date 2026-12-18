# Match graphics: first editorial masters

**Working direction, not approved brand or runtime output.** These editable SVGs test two sports-media compositions. Clubs, scorelines and player names in all samples are fictional. The typed GitBall header is a temporary placeholder while the separate custom identity is reviewed. Previously verified production templates, data and rendering are unchanged.

[View the rendered five-up PNG](../previews/editorial-match-study.png) · [Editable contact sheet SVG](../previews/editorial-match-study.svg) · [Compare actual score type treatments](type-comparison.svg)

| Master | What it proves |
| --- | --- |
| [Full time · dark 3–1](fulltime-dark.svg) | Two ordered score anchors and an aligned, secondary list of goal scorers |
| [Full time · light 0–0](fulltime-light-0-0.svg) | Long names wrap to two lines; a confirmed draw at 0–0 has no scorers |
| [Full time · dark 10–2](fulltime-dark-10-2.svg) | Both score slots accept two figures; a nonzero result with unavailable scorers is distinct from 0–0 |
| [Goal · dark 67′](goal-dark.svg) | A goal graphic leads with the event and scorer; the updated score is secondary |
| [Goal · light 90+8′](goal-light-no-scorer.svg) | Stoppage time and a long scoring team remain legible; no scorer is invented |

## Editorial rules

- Think match programme and scoreboard, not dashboard. Two score positions anchored to their respective clubs; one restrained pitch motif and one colour accent. Keep home/away order without using colour as evidence.
- Full time reads score → clubs → status in two seconds. Goal reads event → scorer or team → score after goal. The low-contrast field lines are decoration only.
- Separate supplementary information. The footer of a preview says “Fictional match.” When these become runtime outputs, a confirmed archival result must have quiet but readable source and historical labels. Keep attribution and evidence qualifications in the accompanying product payload wherever the channel can preserve them. Do not replace absent scorer data with a guess.
- Score glyphs and GOAL use Barlow Condensed Bold; supporting text uses Manrope. A rendered same-score comparison with Space Grotesk showed Barlow keeps 10–2 dense enough to be emphatic without crowding club blocks; Manrope is less display-driven but easier on names and detail. Fonts are local requirements for faithful reproduction, not bundled binaries or remote loads. Do not distribute a font file without its licence.
- Preview palette text contrast: ink 15.58:1 or better, supporting text 6.82:1 or better, accent 7.40:1 or better on the intended light/dark surfaces. Hairlines are decorative. Both palettes preserve the same reading order.

## Reference observations

- [FC Barcelona’s official match centre](https://www.fcbarcelona.com/en/matches/141538): score isolated from scorer details, recognisable opponent pairs. Borrow the separation, not assets, colours or layout.
- [UEFA’s official Chelsea–Barcelona match page](https://www.uefa.com/uefachampionsleague/match/2045976/): separate match context, time-based facts and stats. Don’t pile the sections into one share card.
- [FotMob’s own results listing](https://www.fotmob.com/en): immediate match-state context and disciplined rows. Retain clarity while using a separately composed editorial graphic.
- [Impeccable skill source](https://github.com/pbakaus/impeccable/blob/main/plugin/skills/impeccable/SKILL.md), [craft floor](https://github.com/pbakaus/impeccable/blob/main/skill/reference/craft-floor.md) and [critique rubric](https://github.com/pbakaus/impeccable/blob/main/skill/reference/critique-rubric.md): preserve product truth, remove extraneous load, check rendered text and hierarchy in both themes, and refine before adoption. Source consulted; no external launcher run.

No reference images, crests, photos, or private screenshot content are redistributed in these assets. The editable masters contain only original geometric elements and fictional example data.

## Render and review

From the repo root with Inkscape and the local font families available:

```sh
inkscape design/templates/fulltime-dark.svg --export-type=png \
  --export-width=320 --export-filename=/tmp/gitball-fulltime-320.png
inkscape design/templates/goal-light-no-scorer.svg --export-type=png \
  --export-width=390 --export-filename=/tmp/gitball-goal-390.png
```

The second round tightens score spacing, aligns and enlarges scorer rows, removes redundant status, cuts the goal event panel on one side and wraps the longer goal team before the pitch gutter. Score-only 0–0 and nonzero unknown-scorer masters are 720×756 rather than 720×840. Author reviewed actual rendered 320 px images for all five cards and 390 px cards in the rasterized contact sheet. Long team names and double digits remained inside their column; the missing-scorer goal and 0–0 fixture remained distinguishable. This proves a design preview, not output inside a messaging or assistant app. Complete independent visual review and validate the final custom logo, wide/long names and channel-specific compression before switching production defaults.
