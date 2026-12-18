# Visual review gate

A rendered design can be inaccurate or unattractive even if the code is correct. The author and a separate visual reviewer should use the same inputs, widths and conditions to compare the candidate with the reference and previous iteration.

## Evidence to record

- Asset/source revision, deterministic input, renderer and fonts actually resolved, dimensions, theme, file format and byte size; include an original editable source and real output. Mark a screenshot as static, test host or actual client.
- A one-line first-glance account written before inspecting the code: what was dominant, and what was missed or mistaken? Name one issue the reviewer would fix and recheck it after revision.
- Review actual 320px and 390px phone-sized images or layouts and at least one intended output size. Use both light and dark. Test a valid long accented name, text wraps, missing imagery and source/unknown/synthetic states. Export-size and compressed legibility are separate checks; state if recompression is simulated.
- Confirm no invisible semantic dependency on color. Target 4.5:1 text contrast (3:1 for qualifying large text), 3:1 control/focus contrast against adjacent colors, visible keyboard focus and meaningful text fallback. Aim for 44 × 44 CSS px touch targets; never rely on hover for essential information. Respect reduced motion.
- Do not share licensed references or private screenshot captures unless authorized. Synthetic inputs must be visibly identified where a fan could mistake them for real. Historical/snapshot limitations must remain legible; no implied live connection.

## Required master-template probes

| Template | Compare rendered cases | Hold if |
| --- | --- | --- |
| Full-time | 0–0, 3–1, 10–2; long names; with and without verified scorers/crests | Any digit competes with decorative elements or data is inferred |
| Goal | Long scorer, 90+4, no assist/person asset, explicit overturned goal with appropriate status | A corrected score looks like a new goal or a minute is clipped |
| Comparison | Two and wider comparisons, unequal and tied values, missing values, comparable denominator and period | Unknown reads as zero, biased axes, unsupported plain football totals |
| Lineups | Confirmed XI, spacing across positions, long names, roster-only unknown formation | A published/listed role is invented or portrait is required to decode |
| Standings | Long club names, tied points, multiple pages, stale/partial snapshot, compact numeric columns | Rank or units are unclear, results alter on pagination, or live/official is implied |

Block on wrong facts, unreadable primary information, broken interaction, unauthorized media, unsent source attribution or mislabeled release readiness. Before declaring a master ready, attach evidence and give a brief comparison with a professional reference. A screenshot requirement that could not be met is a remaining qualification, not a pass.
