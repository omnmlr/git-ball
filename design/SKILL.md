---
name: gitball-design
description: Design, render or independently review GitBall graphics and interfaces, keeping football outcomes readable and accurate across media, messaging and assistants.
---

# GitBall visual workflow

Use this local skill for public graphics, template changes, cards, charts, onboarding, settings and interactive tools. Skip it for backend-only changes that preserve displayed output.

1. **Context.** Read [DESIGN.md](../DESIGN.md), [tokens](tokens.json), [references](references/README.md), the current source and rendered surfaces, and the approved [full-time Relay reference](templates/fulltime-reference-dark.svg). Read the [canonical Relay asset guide](brand/README.md) before placing the wordmark or mark. Describe the fan, the surface (share/read/operate), its first question and the one element that should dominate. Write down facts and uncertainty that cannot change.
2. **Consider real competitors.** Keep the approved Relay identity fixed for routine work. If asked to explore a genuinely new shape or a future identity redesign, show meaningfully different approaches at equal fidelity, not recolors. Compare with a professional source plus the original GitBall surface. Carry the strongest design through light, dark and imagery-free usage. For a small fix, preserve the rest of the existing identity and layout.
3. **Compose.** Draft layout and type on actual long names, dates, scores or units. Use one focal point. Structure follows football information: timelines for time, aligned rows for ranks, pitch marks only for known positions. Keep interactions native, focused and cheap. Separate data binding, composition and export. Keep source-labeled, accessible plain text. Use original paths or assets with documented rights.
4. **Render and critique separately.** Render the intended distribution size and the phone preview, not just the template. Ask a different reviewer to inspect pixels as a hurried fan before reading code, then review overflow, contrast, touch targets, keyboard/focus, state and factual accuracy. A screenshot of a test host is not a named consumer-client qualification. Never weaken browser settings to get a screenshot.
5. **Refine and show evidence.** Revise the highest-impact findings, re-render the same tough examples, and document observed improvements and remaining limits. Save editable SVG/vector or component source and lightweight rendered previews, with commands, themes, exact input provenance and size in the PR. Use [review.md](review.md) as the acceptance gate. Approval of a design reference does not qualify a derived surface, switch runtime defaults, or authorize external release.

## Method provenance and local adoption

- **Primary: [Impeccable](https://github.com/pbakaus/impeccable/tree/e27f603ee6259fd7a7bc1429b9006a1bb3f16bca/skill)**, Apache-2.0. Source reviewed: the core guide and its replacement-world and critique rubrics. Applied here as grounded competing directions, mode-aware choices, screenshot-based critique and refinement while preserving product truth.
- **Supplement: [Anthropic Frontend Design](https://github.com/anthropics/skills/tree/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/frontend-design)**, Apache-2.0 with local skill license file. Applied here as sports-specific type, hierarchy, a deliberate point of view and writing from the fan's perspective.
- **Supplement: [UI/UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/tree/b8120d26abb98dd435d8fdc47f780e44475b357b/.claude/skills/ui-ux-pro-max)**, MIT. Applied here as direct accessibility, responsive, interaction and chart checks rather than treating published palettes as presets.

This original GitBall skill incorporates the methods without copying upstream text, code, datasets or artwork. A worker can use it immediately by reading it in the repository. The upstream packages, executable launchers, global configuration and CLI databases are **not installed or vendored** by this workflow. Optional future installation is a separate, source-reviewed tool operation, not a requirement for rendering or independent review. Do not run opaque bootstrap commands, share private input with a hosted design tool, or treat upstream plugin text as permission.
