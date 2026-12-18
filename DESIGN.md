# GitBall design

**GitBall** · **Sports, for everyone.**

## Direction

GitBall should feel like a football desk that knows exactly what to put on the screen. One glance tells a fan what happened; a second answers the next question. Start with the score, decisive event, comparison or rank. Never let the frame, brand, source text or navigation overpower it.

- **Brand:** the approved identity is **Relay**, with a custom title-case GitBall wordmark and standalone, extended capital G. Use the matching light/dark [canonical Relay assets](design/brand/README.md), not typed substitutes, a reconstructed G, or an additional G beside the wordmark. Keep **Sports, for everyone.** as the tagline.
- **Dark:** near-black pitch, white text and controlled violet. **Light:** white paper, dark ink and a darker violet. Light is an actual composition, not an inverted screenshot. Default to host preference in interactive surfaces; standalone graphics can be theme-selected.
- **Typography:** test Barlow Condensed and Sora for scores; test Manrope and Inter for browsing, names and data labels, with Space Grotesk as an alternate. Evaluate actual renders using accented names, varied digits and availability in the production renderer. The [working tokens](design/tokens.json) provide provisional stacks, not a claim that fonts are installed or approved. Do not ship or embed a font without an appropriate license and notices.
- **Signature:** disciplined alignment, confident numerals and quiet pitch notation. Subtle diagonal violet texture is part of the approved dark reference; don't expand it into competing gradients, rounded KPI grids, imitation club crests or football clipart. Accent color may mark a specific club or event, but printed labels and icons still carry meaning.

## Approved compositional reference

The approved starting point is the editable [full-time dark reference with the Relay wordmark](design/templates/fulltime-reference-dark.svg). Its score reads first, then the paired club identities and the compact competition context. Scorers sit below the divider when the evidence supplies them. Keep the masthead and footer quiet. The reference result, scorers and initials are fictional; the supplied private screenshot remains outside the repository. The [reference guide](design/templates/fulltime-reference.md) records the local derivation.

When extending this direction, inherit the wordmark placement, information rhythm, restrained violet/paper treatments and strong numeric alignment. Change the composition to fit the fan's first question; a pitch, comparison and table should not be replicas of a score graphic. This approval does not extend to every derivative, change default graphics, validate named clients, or authorize a launch.

## Master compositions

| Surface | Primary read | Supporting detail | Safe fallback |
| --- | --- | --- | --- |
| [Full-time](design/templates/fulltime-reference.md) | Huge score, with recognizable home and away identities | Competition/date, aligned scorers and minutes | Initials or full names; omit unavailable scorer data rather than blank placeholders or guesses |
| [Goal](docs/EDITORIAL-GOAL-CARD.md) | Scorer and minute, followed by updated score | Team identity, assist only if confirmed | Use text and typography; confirmed correction is its own plain status, never inferred from a change |
| [Comparison](design/templates/relay-archive-studies.md) | Player names and a small number of meaningful differences | Comparable time period, units and sample, with compact sources | Initials instead of photos; unavailable is not zero, and a narrower source metric is not an official total |
| [Lineups](docs/EDITORIAL-LINEUP.md) | Team and clearly marked starting XI | One honest formation or a clear roster with shirt numbers | If positions/formation are unknown, use the roster; no invented pitch placement |
| [Standings](design/templates/relay-archive-studies.md) | Rank, teams and points | Competition/date, played and goal difference as useful; declared tie handling | No images needed; title/caption states archive or unofficial reconstruction when applicable |

The full-time reference, recorded-goal and starting-XI exports documented here are local, offline and explicitly opt-in. The linked Relay comparison and table are static studies, not a new live feed or default client design. A surface needs separate evidence before being described as live or ready in a named client.

Interactive surfaces should resemble a well-edited match centre: flat scanable rows, clear selection, natural line wraps, focus and loading states, and a genuine text fallback. One label for data state belongs near the context; a single source detail can live in the footer, accompanying message, or an expandable panel. Preserve license-required attribution wherever it needs to travel with an exported asset.

## Responsibilities

Keep validated sports data and source/uncertainty logic distinct from editable compositions and rendering. Renderers consume named presentation roles and verified data, not scraping or adapter state. Match images, text responses and MCP widgets may vary in layout but cannot change the underlying score or certainty. Use scoped, original sample data or labeled historical data with rights; never copy a private reference, branding, crests, or imagery into the repository without approval.

Use the [local workflow](design/SKILL.md) and [visual review gate](design/review.md) before changing a consumer surface. Professional [references](design/references/README.md) set a craft bar, not a template library.
