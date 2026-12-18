# GitBall design

**GitBall** · **Sports, for everyone.**

## Direction

GitBall should feel like a football desk that knows exactly what to put on the screen. One glance tells a fan what happened; a second answers the next question. Start with the score, decisive event, comparison or rank. Never let the frame, brand, source text or navigation overpower it.

- **Brand:** custom letterform, title-case GitBall and an extended capital G that can stand alone. Compare at least three structurally distinct marks at the same size and weight. Choose from rendered marks; this document does not approve a particular logo.
- **Dark:** near-black pitch, white text and controlled violet. **Light:** white paper, dark ink and a darker violet. Light is an actual composition, not an inverted screenshot. Default to host preference in interactive surfaces; standalone graphics can be theme-selected.
- **Typography:** test Barlow Condensed and Sora for scores; test Manrope and Inter for browsing, names and data labels, with Space Grotesk as an alternate. Evaluate actual renders using accented names, varied digits and availability in the production renderer. The [working tokens](design/tokens.json) provide provisional stacks, not a claim that fonts are installed or approved. Do not ship or embed a font without an appropriate license and notices.
- **Signature:** restrained pitch notation, disciplined alignment and confident numerals; avoid decorative gradients, rounded KPI grids, imitation club crests and football clipart. Accent color may mark a specific club or event, but printed labels and icons still carry meaning.

## Master compositions

| Surface | Primary read | Supporting detail | Safe fallback |
| --- | --- | --- | --- |
| Full-time | Huge score, with recognizable home and away identities | Competition/date, aligned scorers and minutes | Initials or full names; omit unavailable scorer data rather than blank placeholders or guesses |
| Goal | Scorer and minute, followed by updated score | Team identity, assist only if confirmed | Use text and typography; confirmed correction is its own plain status, never inferred from a change |
| Comparison | Player names and a small number of meaningful differences | Comparable time period, units and sample, with compact sources | Initials instead of photos; unavailable is not zero, and a narrower source metric is not an official total |
| Lineups | Team and clearly marked starting XI | One honest formation or a clear roster with shirt numbers | If positions/formation are unknown, use the roster; no invented pitch placement |
| Standings | Rank, teams and points | Competition/date, played and goal difference as useful; declared tie handling | No images needed; title/caption states archive or unofficial reconstruction when applicable |

Interactive surfaces should resemble a well-edited match centre: flat scanable rows, clear selection, natural line wraps, focus and loading states, and a genuine text fallback. One label for data state belongs near the context; a single source detail can live in the footer, accompanying message, or an expandable panel. Preserve license-required attribution wherever it needs to travel with an exported asset.

## Responsibilities

Keep validated sports data and source/uncertainty logic distinct from editable compositions and rendering. Renderers consume named presentation roles and verified data, not scraping or adapter state. Match images, text responses and MCP widgets may vary in layout but cannot change the underlying score or certainty. Use scoped, original sample data or labeled historical data with rights; never copy a private reference, branding, crests, or imagery into the repository without approval.

Use the [local workflow](design/SKILL.md) and [visual review gate](design/review.md) before changing a consumer surface. Professional [references](design/references/README.md) set a craft bar, not a template library.
