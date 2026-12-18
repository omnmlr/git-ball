# GitBall

**Sports, for everyone.**

GitBall is a free, self-hostable football companion for the chats you already use. Ask who is playing, check a past result, or settle a football argument without leaving the conversation.

## Use GitBall with your assistant

Send your assistant the repository link and ask: “Set up GitBall in this app and verify an actual football result.” Start with the [installation guide](INSTALL.md). Local MCP clients can query fixtures and recorded results without an API key. The [assistant setup checks](AGENTS.md) help distinguish a real tool call from an ordinary chat answer. There is no public GitBall MCP endpoint yet.

## Try it locally

Python 3.10+ and an IANA time-zone database are required. No token, server, or paid API is needed.

```sh
python3 gitball.py --data examples/synthetic.json --source 'Synthetic demo' \
  --now 2025-08-16T18:30:00+01:00 \
  --whatsapp-fixture examples/addressed.json
```

The data in that example are synthetic. [Run it with an actual OpenFootball season](PRODUCT-USAGE.md), or browse the [research and first pilot plan](research/README.md).

- **Football snapshots:** ask in English or Nigerian Pidgin for dated fixtures, kickoff windows, and results in the configured league. Answers distinguish snapshots from live data.
- **WhatsApp:** local replay of deliberately addressed group and direct messages. No WhatsApp connection or Baileys session.
- **Telegram:** opt-in adapter for a dedicated bot and explicitly allowed chats; tested against a simulated API, not yet with real users. [Setup and current limits](PRODUCT-USAGE.md).
- **Analytics:** [reproduce an offline team-strength comparison](analytics/README.md) on 1,140 English Premier League matches. It is not a live forecasting service or a player-rating system.

No public bot, cleared live score feed, goal alerts, Discord adapter, or broadcast directory is operating yet. GitBall does not parse or retain ambient chats.

[Contribute](CONTRIBUTING.md) · [Security and privacy](SECURITY.md) · [MIT License](LICENSE)

## Phase 2 pilot

[WhatsApp adapter setup](adapters/whatsapp/README.md) · [Phase 2 results and limits](PHASE-2.md) · [Black-and-purple card example](examples/SCORE-CARD.svg)
