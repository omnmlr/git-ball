# Audit two local football snapshots

This **read-only, offline** tool compares two authorized local GitBall-format JSON snapshots for the same operator-selected competition and date range. It cannot determine which provider is correct, certify data rights, identify live changes, or publish or modify a canonical dataset. Use one competition/season slice per run; supplying `--competition` labels your chosen scope, not a check that both input files contain only that competition.

Each input has a `matches` array with `date` (YYYY-MM-DD), optional local wall-clock `time` (HH:MM or HH:MM:SS), `team1` (home), `team2` (away) and optional `score` (array `[home,away]` or object `{"ft":[home,away]}`). Supply only finished regular-time scores and unscored fixture rows, not live scores, shootouts or awarded results. The exact source spelling for every eligible team must be mapped by hand, once per source; there is no fuzzy or case-insensitive matching. An example aliases file for fictional teams:

```json
{"left":{"Home FC":"Example Home","Away FC":"Example Away"},"right":{"Home":"Example Home","Away":"Example Away"}}
```

```sh
python3 -m gitball_snapshot_audit --authorized-local-data \
  --left /private/a.json --left-label 'Archive A; edition 1' --left-zone UTC \
  --right /private/b.json --right-label 'Archive B; edition 3' --right-zone Africa/Lagos \
  --aliases /private/aliases.json --audit-zone Africa/Lagos \
  --competition 'Example League' --start 2026-05-01 --end 2026-05-31
```

No external or pasted credentials are needed. Keep datasets outside Git unless redistribution is authorized and use an environment with IANA time-zone data.

- Known times convert to the audit zone; a West Africa date can differ from UTC. A missing time is usable only when the source zone is exactly the audit zone. Ambiguous or nonexistent local times are counted as unalignable.
- Only exact audit date and ordered canonical team pair align. Source-scoped aliases must be one-to-one. Nonmatching dates, orientations or keys do not silently merge. Distinct kickoffs for the same date/pair are flagged, even if scores agree.
- Identical reports in one source deduplicate. Distinct observations in the same source for the same date/pair are ambiguous and never selected as authoritative. Partial coverage or an unscored record is not a contradiction.
- JSON includes counts for all findings, up to 100 sorted exception details, omissions, input and map hashes, and names supplied by the operator. Omissions cannot establish that an unavailable fixture did not take place. Compare reports only within the reviewed inputs and scope.

The repository subprocess test uses fictional scores and exercises a midnight zone crossing, duplicate agreement, divergence, a within-source conflict, one-sided coverage and kickoff disagreement. It is not live or provider qualification.
