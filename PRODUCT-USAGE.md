# Try GitBall locally

Python 3.10+ and a working system IANA time-zone database (for example, standard Linux or macOS) are required. No account, server, or paid API is required.

```sh
python3 gitball.py --data examples/synthetic.json --source 'Synthetic demo' --now 2025-08-16T18:30:00+01:00 --whatsapp-fixture examples/addressed.json
python3 -m unittest discover -s tests -v
```

The replay data is synthetic. The WhatsApp fixture is a canonical event envelope, not a real WhatsApp session. Group messages receive a reply only when the envelope identifies them as addressed; direct messages do not need this flag. No messages are sent or persisted.

For an actual historical sample, download the [OpenFootball 2025–26 Premier League JSON](https://raw.githubusercontent.com/openfootball/football.json/master/2025-26/en.1.json) separately, then run:

```sh
python3 gitball.py --data ./en.1.json --source 'OpenFootball 2025–26 Premier League' --ask 'Results on 2025-08-15'
```

Use `--source-zone` to identify the source's local kickoff time zone and `--timezone` for the viewer. Dates lacking kickoff times cannot be localized confidently and are excluded from relative windows. Results describe a snapshot; no live feed, alerts, arbitrary natural-language analysis, or account integrations are qualified.

## Optional Telegram pilot

The adapter uses Telegram's official [Bot API](https://core.telegram.org/bots/api)
with long polling. It is opt-in and only responds in configured chat IDs.
Keep privacy mode enabled and run one polling process per bot, without a webhook.
Private chats accept natural text. In groups, use `/gitball@YourBot fixtures`
or reply directly to the bot; ambient chatter is ignored. Bot and stale
messages are ignored. Set `GITBALL_TELEGRAM_TOKEN` via your shell's protected
environment or service secret settings; never put it on the command line or
commit it.

```sh
python3 telegram_bot.py --data examples/synthetic.json --allow-chat YOUR_TEST_CHAT_ID
```

Mock transport tests cover routing, topics, polling offsets and send failures.
This adapter was not tested against a live account. It does not persist
messages or polling offsets; a restart may repeat a very recent reply.
Do not deploy with synthetic data to an unsuspecting community.
