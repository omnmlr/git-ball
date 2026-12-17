# Check GitBall in a disposable Codex profile

This is a local installation and discovery check, not a ChatGPT connector test.
It uses an installed Codex CLI, Python 3.10+ with time-zone data, and a local copy
of the [OpenFootball 2024–25 English top-flight snapshot](https://github.com/openfootball/football.json/blob/master/2024-25/en.1.json).
No package installation, sign-in, model turn, or public endpoint is needed.

From a trusted GitBall checkout, supply the downloaded snapshot:

```sh
python3 scripts/check-codex-mcp.py /path/to/en.1.json
```

The script starts outside the checkout, uses freshly created HOME, CODEX_HOME and
XDG directories with a minimal environment, and removes them on exit. It checks
that a second CLI process reads the registration, then uses the installed Codex
App Server to discover GitBall's server identity and actual tool descriptors.
Passing discovery does not prove a tool call or model usage.

On a supported local system where App Server can create a thread, try:

```sh
python3 scripts/check-codex-mcp.py /path/to/en.1.json --call
```

This asks the App Server to invoke `find_results` directly. The expected result is
Manchester United FC 1–0 Fulham FC, August 16, 2024, in the configured historical
snapshot. This still does not run inference. The App Server protocol is
version-sensitive; an unavailable method or a sandbox error is a failed
qualification, not a reason to disable security controls.

## Observed evidence

Linux x86-64, Codex CLI **0.172.0-alpha.2**, GitBall
[`7c10fcf`](https://github.com/omnmlr/git-ball/commit/7c10fcff1f2ec1654d288a997169ebb31b4105d0):

| Check | Result |
|---|---|
| Codex CLI configuration persistence | Passed; separate `mcp get` reports enabled STDIO. |
| Codex App Server discovery | Passed; `mcpServerStatus/list` returned GitBall 0.1.0 and `find_fixtures` / `find_results` schemas. |
| Native Codex tool invocation | Blocked before invocation: `thread/start` was rejected by the managed environment with “app-server socket directory must be a user-owned directory with mode 0700”. No model turn or sandbox override was attempted. |
| Standalone MCP SDK 1.32.2, same server and data | Direct STDIO tool invocation returned the expected 1–0 score with `synthetic: false` and `live: false`. This is not a Codex invocation. |

The [Codex MCP setup guide](https://learn.chatgpt.com/docs/extend/mcp) documents
local registration, and [Codex App Server](https://learn.chatgpt.com/docs/app-server)
documents the separate client protocol. [Claude Code STDIO](https://code.claude.com/docs/en/mcp)
and [Gemini CLI MCP](https://geminicli.com/docs/tools/mcp-server/) are documented
integration paths; neither binary was installed in this test environment, so
neither was tested. See [installation](../INSTALL.md) for the other client
routes. Hosted connectors, production inference and mobile were not tested.
