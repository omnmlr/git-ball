# Compare players from a pinned historical archive

GitBall can compare recorded actions for two to four players at the
**2018 men's FIFA World Cup**, without an account, model, or live provider.
This is one historical tournament. It does not answer career, cross-season,
current-form, or all-competition questions.

## Reproduce

Get Events ([Figshare 7770599](https://figshare.com/articles/dataset/Events/7770599),
file ID 14464685) and extract only events_World_Cup.json. Get Players v3
([Figshare 7765196](https://figshare.com/articles/dataset/Players/7765196/3),
file ID 15073721) as players.json. Keep both data files outside Git and
pass the original JSON bytes (do not pretty-print or resave):

    python3 analytics/player_compare.py --events /path/events_World_Cup.json --players /path/players.json "L. Messi" "Cristiano Ronaldo"

Exactly matching archived short/full names or surnames are supported,
ignoring punctuation and accents. Ambiguous names return candidate IDs;
the exact archive IDs for this example are 3359 and 3322. An unknown or
nonparticipating player returns no comparison rather than zeros. The
published archive scope is checked at 101,759 event rows and 64 matches.

Pinned SHA-256 hashes:

    d789b7cd80671a0dd1263150e997d1450e1ed22cddc8beb7bb2a6266b374a869  events_World_Cup.json
    877a111cb1005b73df5645e9338bd74fb4b496bace2fbc545a72abb3b73efa2e  players.json

On December 17, 2026 the official download was not accessible from the
development environment. We verified the entire event payload through
two independent public mirrors: the original file in [the NKMWICZ
worldcup2018data mirror at a4afbf9](https://github.com/nkmwicz/worldcup2018data/tree/a4afbf97ce973c218f8566e1b480ab04299e3bc0)
and the [zoid-archive mirror at bdf35de](https://github.com/zoid-archive/football-data/tree/bdf35deec5e62de68f55e96cf6d3a0954d24645a/wyscout-data).
The two payloads were byte-identical, and the mirror Git file blobs for
players.json were identical. The CLI did not rely on transformed CSV or
transfer metadata. This is a mirrored-data qualification, not a claim to
have contacted or authenticated the originating Figshare archive bytes.
If a source is revised, the CLI rejects it until the pin and evidence are
independently updated.

## What the numbers mean

- The row reports in-match categories tagged by Wyscout, including extra
  time and excluding the shootout period. Matches-with-events is evidence of
  player actions, not an appearance ledger. The toolkit cannot infer time on
  pitch, per-90, xG, or an overall player rating from these records.
- Passes use Wyscout event 8. Accuracy is accurate / (accurate + inaccurate)
  among passes with exactly one recorded accuracy tag; incomplete or
  contradictory tags are excluded, and a zero denominator is null. This
  explicit denominator is not interchangeable with a different source's
  all-pass completion rate.
- Shot actions include normal shots, free-kick shots, and in-match penalty
  attempts. Goal tags exclude own goals and shootouts. Tagged assists are
  separate from official assists; scoring after a deflection can be
  credited differently.
- Sample exact run: Messi 155/186 accurate tagged passes (83.3%) and 1
  goal tag; Ronaldo 85/101 (84.2%) and 4 goal tags. [FIFA confirms Messi's one](https://www.fifa.com/en/tournaments/mens/worldcup/articles/highest-scoring-south-americans-history)
  and [Ronaldo's four](https://www.fifa.com/en/articles/cristiano-ronaldo-portugal-goal-record).
  The archive has one Messi assist tag, while [FIFA describes two assists
  against France](https://inside.fifa.com/tournaments/mens/worldcup/2018russia/news/worldcupathome-france-argentina-russia-2018-3070044).
  Preserve the distinction; do not present the tag count as official or
  infer why the datasets differ.

## Attribution and tests

Data collected by Wyscout; Pappalardo, L. and Massucco, E. (2019),
[Soccer match event dataset](https://doi.org/10.6084/m9.figshare.c.4415000.v5).
The Events and Players item pages label their data [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
GitBall aggregates tagged actions and normalizes displayed names. Preserve
that attribution, scope, and change description when redistributing results.
See [Pappalardo et al., Scientific Data 6, 236 (2019)](https://doi.org/10.1038/s41597-019-0247-7),
[PlayeRank](https://doi.org/10.1145/3343172), and the authors' [event](https://figshare.com/articles/dataset/Mapping_of_event_identifiers_to_event_names/11743836)
and [tag](https://figshare.com/articles/dataset/Mapping_of_tag_identifiers_to_tag_names/11743818)
mappings. This does not redistribute StatsBomb data or include sports logos.

Run local fixture checks with:

    python3 -m unittest discover -s tests -p test_player_compare.py -v

No raw dataset rows are included in the repository. This CLI is not a
deployed MCP tool, a paid-service feed, or a claim of current coverage.

## Compact operator rollup

Build the index once on a machine with the pinned event and player inputs.
Run comparisons later without the 30 MB archive or an internet connection:

    python3 analytics/player_rollup.py build --events /path/events_World_Cup.json --players /path/players.json --out /private/gitball-worldcup2018.json
    python3 analytics/player_rollup.py compare --index /private/gitball-worldcup2018.json "L. Messi" "Cristiano Ronaldo"

Both commands preserve the archived scope, collection revisions and input
SHA-256 pins, CC BY attribution, and distinction between provider-tagged
actions and official stats. The index has 602 event-bearing players,
1,759 normalized name aliases, and no event rows, chat data, secrets,
birthdates, nationalities, or player metadata beyond names/IDs. Do not
commit it or the source data to GitBall. If distributing derived totals,
retain their attribution and scope. Regenerate only after validating new
source bytes and changing the schema/content pins deliberately.

The index is a JSON versioned object with schema, generated_at and content.
Content holds archive/provenance, stats and normalized alias-to-ID lists.
Its canonical content digest is pinned by this release; malformed,
duplicate-key, oversized (> 420,000 bytes), modified and unknown-format
index files are rejected. Independently, generated_at must be canonical UTC
seconds between archive publication and the current operator clock. That
timestamp is build bookkeeping, not source freshness, and is deliberately
not covered by the pinned content digest. A failed build leaves the last
valid index in place. Configure an operator-owned, preferably read-only
path for consumers; don't accept an index path, URL or bytes from an
untrusted chat argument.

Consumer code can import analytics.player_rollup.load_rollup, load the
verified index once at startup, and call its compare method with two to
four strings (names or IDs). The method returns a new source-aware report
and adds rollup_generated_at as an informational field. Unknown or
ambiguous players still fail closed. Pin the filename and keep this
integration opt-in; this PR does not change any deployed transport or
connect an MCP tool.

### Actual local qualification

On the genuine pinned archive, a four-player comparison (Messi, Ronaldo,
Kane and Modrić) matched the full archived CLI in *every* JSON field
except the index's added generation timestamp. Index file size was
203,266 bytes. A separate five-process Linux rehearsal measured:

| Operation | Median wall time | Mean child CPU time | Peak child RSS |
| --- | ---: | ---: | ---: |
| Build from JSON archive | 693 ms | 688 ms | 241,280 KiB |
| Compare two players from full archive | 832 ms | 818 ms | 247,960 KiB |
| Cold compare via verified index | 34 ms | 33 ms | 15,212 KiB |

These include process startup, local cached files, and JSON validation.
They are not cloud, concurrent-load, or network latency measurements.
Build offline where memory allows; only read the compact index on a
small service host. CI uses separate synthetic events; no licensed source
data is needed to run its parity, schema, clock and tampering tests.
