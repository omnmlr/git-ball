# GitBall foundation

GitBall brings sourced football answers into chats where fans are already talking. The useful first loop is: ask a natural-language question, get a short answer with a source and freshness, then share it back to the group. Don't compete with FotMob on league count; its [official listing](https://apps.apple.com/us/app/fotmob-soccer-live-scores/id488575683) already advertises 400+ competitions, alerts, xG, highlights and TV listings. Compete on ending a debate without leaving the chat, and on explicitly saying when the data can't settle it.

## Data and rights

| Source | Purpose | Decision |
| --- | --- | --- |
| [OpenFootball JSON](https://github.com/openfootball/football.json) | Public-domain fixtures and historical results, no key | Default for snapshot queries. Daily update is not live. |
| [OpenLigaDB](https://www.openligadb.de/en/license) | Community fixtures/results; ODbL | Candidate separate adapter; preserve attribution and share-alike obligations, do not mix blindly into a CC0 mirror. [Terms](https://www.openligadb.de/en/terms-of-use). |
| [football-data.org](https://www.football-data.org/client/register) | Token-gated fixture and score data | Application-specific registration and attribution. Free delayed coverage is not a live product solution. Review paid/live terms separately. |
| [football-data.co.uk](https://football-data.co.uk/contact.php) | Historical CSV and odds | Private/academic use terms; not a public product feed. |
| [StatsBomb Open Data](https://github.com/hudl/open-data) | Selected match-event datasets for analytics | Check license before redistribution; follow attribution/branding conditions for published work. Not a broad or live feed. |
| [Cyanheads Sports MCP](https://github.com/cyanheads/sports-mcp-server) | Adapter/namespace design precedent | Its code license does not grant rights to upstream ESPN or TheSportsDB data. |

Observed [OpenFootball 2025–26 Premier League](https://raw.githubusercontent.com/openfootball/football.json/master/2025-26/en.1.json): Liverpool 4–2 Bournemouth is recorded in `score.ft` with half-time data; Aston Villa 0–0 Newcastle is in a legacy score array. Treat date-only fixtures as date-only; never guess a UTC kickoff or silently promote a stale snapshot to a live state. Retain source URL, source edition, retrieval time, coverage and data capability. Keep overlapping providers independent until stable entity mapping and conflict policies exist. If no authorized live feed is configured, answer that live scores and goal alerts are unavailable; show the latest known result only if it is clearly labeled.

For viewing, store territory, rights holder, exact competition or fixture, package when verified, source and last check. A season rights list such as the [Premier League broadcasters](https://www.premierleague.com/es/news/3703577/premier-league-broadcast-deals-for-2025-2028) is not proof that a particular game is carried. Link to official viewing information rather than hosting video or listing unauthorized streams.

## Messaging choices

- **WhatsApp is still the priority experience.** Use an offline adapter with DMs and deliberately addressed or replied-to group messages; ignore background conversation and never retain it. [Baileys’ manifest](https://raw.githubusercontent.com/WhiskeySockets/Baileys/master/package.json) is MIT, currently Node 20+, and includes a WASM bridge and postinstall fetch. No package or number was connected for this research. Pin and audit before a controlled test, not a moving branch. [Session docs](https://github.com/WhiskeySockets/docs/blob/main/authentication/session-management.mdx) and [troubleshooting](https://github.com/WhiskeySockets/docs/blob/main/advanced/troubleshooting.mdx) show app-managed reconnect and demo-grade multi-file auth. Account continuity and real memory consumption remain unmeasured. Do not bypass [WhatsApp rules](https://www.whatsapp.com/legal/messaging-guidelines) or rotate accounts after enforcement.
- **Official WhatsApp is not a drop-in existing-group route.** [Meta Groups API](https://developers.facebook.com/documentation/business-messaging/whatsapp/groups) requires an Official Business Account and creates invite-only groups of up to eight. [Group pricing](https://developers.facebook.com/documentation/business-messaging/whatsapp/groups/pricing) uses deliveries per recipient; five recipients seeing ten eligible group replies per day for a month consume 1,500 deliveries. Templates can incur charges independently.
- **First legitimate external pilot:** [Telegram](https://core.telegram.org/bots/faq) with group privacy mode, no admin privileges, commands and explicit replies. [Discord interactions](https://docs.discord.com/developers/interactions/receiving-and-responding) can follow without privileged message-content access. Neither requires connecting Francis’s WhatsApp account.

Architecture: platform adapter → addressed-message guard → deterministic English/Pidgin intent plus team lookup → normalized sport queries → source/status-aware renderer. Optional analytical reasoning belongs outside the live-query hot path. For future notifications use one poll per competition/provider, durable event idempotency per destination, a versioned correction event for retractions, and per-group admin opt-in, quiet hours and caps. Crash recovery and auth should be distinct from sports data and never transmit private chat for unrelated analytics.

## Verification and growth gates

1. Ship a no-credential local workflow. Prove both source formats and the WhatsApp event envelope, including unaddressed-group suppression. Keep synthetic and observed-source evidence separate.
2. Qualify a rights-cleared live feed and measure its event delay; showcase live alerts only after this gate. Without that, pilot historical fact-checking and dated fixtures on an official bot rail.
3. Compare chat answers with users’ current methods: response latency, answer correctness, provenance, returns, repeat queries and voluntary invites. Ask for no full group logs.
4. Provide a config example, container/self-host instructions, provider contract and simple contribution path for locality-specific coverage. Do not buy stars, gate features or send unsolicited promotions. A clearly marked sponsor in an opted-in digest is preferable to an ad on every answer.
