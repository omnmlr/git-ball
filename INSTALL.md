# Install GitBall

Tell your assistant: “Set up [GitBall](https://github.com/omnmlr/git-ball) for this app. Verify an actual football result, and tell me whether it is historical or live.”

## Local, free, no sign-in

Clone or download the repository. Use Python 3.10+ and the system IANA time-zone database. No Python packages, accounts, AI key, network listener, or phone number are required for the local football tools. [Download the OpenFootball historical season](https://raw.githubusercontent.com/openfootball/football.json/master/2025-26/en.1.json) separately as `en.1.json`. Review source permissions before distributing data or serving it to other users.

```sh
python3 gitball.py --data ./en.1.json --source 'OpenFootball 2025–26 Premier League' --ask 'Results on 2025-08-15'
```

Expected from that source: Liverpool 4–2 Bournemouth, full time, August 15, 2025. This is a historical snapshot, not a real-time score. For a no-download demonstration, use [the synthetic fixture](examples/synthetic.json) as described in [the local walkthrough](PRODUCT-USAGE.md); never present its results as real.

## Connect a local MCP client

Use these values in your client's STDIO setup. Replace both paths with absolute paths on the computer that runs the client, and use your environment's Python 3 command:

```text
Command: python3
Arguments: /absolute/path/git-ball/gitball_mcp.py --data /absolute/path/en.1.json --source "OpenFootball 2025–26 Premier League"
```

When your client accepts a JSON argument array, put the source label in a single argument (do not include literal quote characters). To use synthetic data, add `--synthetic` and use a synthetic source label. Use `--source-zone` for the feed's kickoff time zone, `--timezone` for the displayed time zone and `--observed-at` only if you know the snapshot's actual observation time. Use `--as-of` with an explicit UTC offset for historical replay. Restart the MCP server after replacing the snapshot. Verify the code you run and preserve existing connector settings.

| Local client | Official configuration |
| --- | --- |
| Codex | [MCP configuration](https://learn.chatgpt.com/docs/extend/mcp). Use `codex mcp add gitball -- python3 ...` or the local STDIO form. |
| Claude Code | [MCP setup](https://code.claude.com/docs/en/mcp). Use `claude mcp add --transport stdio gitball -- python3 ...`. |
| OpenCode | [MCP servers](https://opencode.ai/docs/mcp-servers/). In OpenCode v2.5.1, place the entry under `mcp.servers.gitball`, set `type: local` and `protocol: legacy`, and put the command and arguments in one array. |
| Gemini CLI | [MCP server setup](https://geminicli.com/docs/tools/mcp-server/). Use the `mcpServers` mapping with `command` and `args`. |
| Google Antigravity IDE | [MCP settings](https://antigravity.google/docs/ide/mcp). Use **MCP Store → Manage MCP Servers → View raw config**, then add a local STDIO entry. |

Ask: “Use GitBall's `find_results` for August 15, 2025. Show the result and source.” For a direct tool call, pass `{"date_from":"2025-08-15","date_to":"2025-08-15"}`. Check that the host actually invoked the tool and that the returned record matches the historical result above. `find_fixtures` and `find_results` cover the configured snapshot only; they report pagination, timezone, source and whether the file is synthetic. A past kickoff without a score stays unconfirmed. Both tools were exercised in subprocess tests, and an MCP SDK client verified a real historical result. OpenCode v2.5.1 also reported GitBall connected with the local configuration above. This checks native discovery, not host model inference. The other clients in the table are documented setup routes, not end-to-end qualifications.

### Explore a season

- “Compute the Premier League table through May 24, 2026.” Use `compute_standings`. On the above season file the derived table has 20 clubs and counts 380 results. Deductions and league-specific tie-breaks are not represented; it is not an official table.
- “Compare Liverpool FC and AFC Bournemouth head-to-head in this season.” Use `report_team_form` with both full team names and a through date; omit the opponent for recent form, and the result separates home and away samples.
- “Compare Arsenal FC's results before and after March 1.” Call `report_team_form` for two non-overlapping windows using `since` and `through` (both inclusive in the source calendar). Compare `period_totals` and games played, not just the capped `matches` sample. Unequal opposition, venues and sample sizes limit interpretation; this does not show what caused a change.

Analytics use the source's calendar date. The server checks the time at each invocation unless `--as-of` pins a replay, but it never updates the operator's snapshot or implies live coverage. Start it again after updating the input file. `--competition` may supply a more specific competition or season label.

For a same-machine client that only supports HTTP, see the [private loopback pilot](docs/PRIVATE-MCP-HTTP.md).

### Optional: compare 2018 World Cup players

The two-to-four-player comparison tool is hidden unless **you** build the
[pinned historical rollup](analytics/PLAYER-COMPARISON.md#compact-operator-rollup)
and add `--player-rollup /absolute/path/gitball-worldcup2018.json` to the
local stdio or private loopback HTTP startup arguments. Do not transfer the
index into the chat or put it in Git. The connector loads and verifies it
once; a missing or invalid configured index fails startup with an operator
message. Remove the optional flag if you only want ordinary score tools.

Try “Use GitBall's `compare_players` for L. Messi, Cristiano Ronaldo and
H. Kane.” The only tool input is names or archive IDs; it never takes a
path or URL. The result is a **2018 historical archive**, independent of
the fixture snapshot and its replay time. It counts Wyscout-tagged actions,
not official totals, per-90, xG, current form, or live data. Keep the
included Pappalardo/Massucco attribution and CC BY 4.0 source links when
sharing comparisons. This is an opt-in local tool, not evidence of a
hosted provider integration.

### Optional results and standings card

A compatible MCP Apps host can render `find_results` or `compute_standings`
as a read-only card with Previous/Next controls. Standings show rank, played,
goal difference and points through the configured source date; they are not
official league standings. Both tools still return plain JSON text when the
host does not render the card. The card makes no direct network requests;
only the originating MCP host can retrieve the next page.

An optional local browser rehearsal uses the official MCP JavaScript SDK
(verified with 1.32.2), Node.js 22+ and a headless Chromium executable with its normal browser
sandbox available. It starts
a local-only test host, embeds the card in a sandboxed iframe and exercises real
SDK tool calls with the **synthetic** example. Set both environment variables
to installed tool paths and run from the repository root. A sandboxed blank-page
preflight must pass before the SDK or local host starts. If your runner cannot
start Chromium this way, use a supported host rather than disabling Chromium's
sandbox:

```sh
export GITBALL_TEST_MCP_SDK=/path/to/node_modules/@modelcontextprotocol/sdk
export GITBALL_HEADLESS_CHROMIUM=/path/to/chromium
node scripts/check-mcp-app.mjs
node scripts/check-mcp-app.mjs --standings
```

This fixture checks 320px/390px and both themes; it is not a test inside the
ChatGPT, Claude, Grok or Gemini apps.

## Hosted chat apps: endpoint not available yet

Do not paste the GitHub URL into connector settings: it is a repository, not an MCP endpoint. These are starting points for checking your account once a trusted operator supplies a verified public HTTPS URL:

- **ChatGPT:** [Plugins](https://chatgpt.com/plugins) → **+ → Add custom MCP server**, if it appears for the account and workspace on web. [OpenAI setup and eligibility](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt).
- **Claude:** [Connectors](https://claude.ai/customize/connectors) → **Add custom connector** if available. [Anthropic setup](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp).
- **Grok:** [Connectors](https://grok.com/connectors) → **New Connector → Custom**. [Grok setup](https://docs.grok.com/grok/connectors).
- **Gemini:** Follow [Google's eligibility and private custom app setup](https://support.google.com/gemini/answer/17209137). Do not equate Gemini CLI with the consumer app.

If your current assistant has no local execution and no usable connector, it cannot start GitBall by reading this repository. Don't buy a plan or invent a server address to get around it. Local sports tools do not call any generative AI provider; an external assistant may process sports results sent through its own client. The separate [WhatsApp adapter](adapters/whatsapp/README.md) and [Telegram pilot](PRODUCT-USAGE.md#optional-telegram-pilot) are not requirements for MCP.

If GitBall helped, you're welcome to leave an optional [GitHub star](https://github.com/omnmlr/git-ball).
