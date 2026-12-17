# Acceptance and pilot gates

## Local acceptance

The offline replay is the initial run path, not footage of a chat service. A local test should demonstrate:

1. Common English and Nigerian Pidgin requests for dated fixtures and past results.
2. A snapshot with a real historical result, linked to its pinned artifact.
3. Silence for unrelated group messages and an answer for an explicit addressed request.
4. No claims about a live score, unsupported club, scorers or broadcast where no source exists.
5. UTC conversion when a source supplies a kickoff time; no invented time when it doesn't.
6. A reproducible historical benchmark distinct from the production answer path.

## First real-user pilot

Use one explicitly approved Telegram group with privacy mode and a dedicated bot identity. Start with date/result questions; gather optional feedback outside the bot and aggregate only intended requests and errors. Do not promise live notifications yet. Check that group opt-in and removal are understandable, that replies add value, and that the bot stays silent on ambient conversation. Neither a fixture replay nor a mocked bot API counts as this pilot.

To qualify live football, verify redistribution permission, supported tiers and territories, compare offered coverage against the target leagues, and capture latency from a trusted timestamp where available. Test duplicate deliveries, provider correction and delayed fixture states before alerts go to real users.

No private WhatsApp account, bot credential, production service, cloud spend, deployment or announcement is needed for the local acceptance work.

## Initial observed evidence

Python 3.12.16 on Linux: 11 product/adapter tests and two analytics tests passed. The historical source matched SHA-256 `d6070bdf731546ccf97767f062e8af4bd26dd309dee69f6092025bf9c78f43c1` and displayed Liverpool 4–2 Bournemouth for August 15, 2025. Replay tests are separate from source integration. Independent review found unsupported-query fallback, future-final leakage and fixture/result misclassification; targeted tests cover their corrections. Independent Telegram transport simulation made two expected replies from six updates, suppressing unsolicited, stale and unapproved-chat cases. Offset durability after restart is not provided.

Run `(cd analytics && sh fetch-data.sh)` and then `python3 analytics/query_latency.py analytics/data/2025-26.json`. For 380 rows and eight batches of 100, median batch mean was 0.970 ms (0.871–1.023 ms): JSON decoding, normalization and local query only. No provider response time, messaging latency, peak traffic or device capacity was measured.
