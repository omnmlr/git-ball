# Standings and comparison: editorial ledger

These editable concept masters use the GitBall spelling in provisional text. They are not a substitute for the final custom wordmark. These static assets do not change the shipped assistant view. Apply the same restrained ledger composition to the interactive view separately, after browser validation.

| Composition | Dark | Light |
|---|---|---|
| Standings | [SVG](../templates/standings-dark.svg) · [390px preview](../previews/standings-dark.png) | [SVG](../templates/standings-light.svg) · [390px preview](../previews/standings-light.png) |
| Player comparison | [SVG](../templates/comparison-dark.svg) · [390px preview](../previews/comparison-dark.png) | [SVG](../templates/comparison-light.svg) · [390px preview](../previews/comparison-light.png) |

Long-name exercise: [editable SVG](../templates/comparison-long-name.svg), [320px render](../previews/comparison-long-name-320.png), [390px render](../previews/comparison-long-name-390.png). Two deliberately long fictional names wrap at word boundaries independently, without touching their opposite columns.

## Reference decisions

- [FotMob league table](https://www.fotmob.com/leagues/47/table/premier-league): table is a task in its own right, with the competition and season ahead of the data. Give each column one job rather than boxing each team.
- [OneFootball](https://onefootball.com/en/home): competition-to-table information architecture is a reference, not a color or asset source; the dedicated table page was unavailable to the research tool.
- [Opta Analyst](https://theanalyst.com/): framing precedes evidence. Start with a clear sporting headline, then let the numbers do the work.
- [Squawka comparison tool](https://www.squawka.com/en/stats/): compare measurable categories side by side. The paired bars share a scale **only within each row**; the printed numbers are the exact values. Never convert event tags into official goals or assists.
- [Agent Extensions](https://github.com/omnmlr/agent-extensions): take the discipline of restrained purple notes and consistently composed local assets, not its logo or layout.

Primary critique: [Impeccable](https://impeccable.style/) Operate/Read guidance and its contrast, responsive, and typography audit. Use [Anthropic Frontend Design](https://github.com/anthropics/skills/tree/main/skills/frontend-design) for sports-specific direction rather than a nested SaaS dashboard; use [UI/UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) for touch-target, focus, labels, and accessible data presentation. The upstream guidance was read, not executed, and no third-party fonts or imagery were redistributed.

## Inputs and evidence

The league template shows a reconstructed top five from [OpenFootball’s archived season](https://github.com/openfootball/football.json/blob/master/2024-25/en.1.json); official adjustments are not implied. The animated/interactive card still discloses its snapshot assumptions and preserves the exact existing plain-text fallback. Comparison names and numbers are explicitly fictional; no real-player or match facts are inferred. Never choose a bar or “winner” solely because it has a larger magnitude if the metric has no preferred direction.

SVGs were rasterized and inspected at 320px and 390px in both themes. The PNG files for the four normal masters are 390px; the two long-name files show both sizes. They use local font fallback and no external image requests. Review at 320px, keyboard traversal in the interactive card and host-specific layout before treating the interactive view as device-qualified. Replace provisional lettering and transient color values with final shared design tokens when the brand decision is integrated.
