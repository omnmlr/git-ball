# Local AI settings and bring-your-own-key

GitBall's free football functions do not use a model. This is a self-hosted
operator library, not a hosted settings page or an active bot command.
Do not paste an API key in a conversation, command, config file, screenshot,
issue, or Git. No new provider account or payment is required to use Sports Only.

| Mode | Currently allowed | Credentials |
| --- | --- | --- |
| Sports Only (default) | Existing deterministic sports response. | None inspected. |
| Minimal AI | An approved loopback Ollama model, or explicitly OpenRouter's documented free router. | Ollama: none. OpenRouter: operator-owned environment or private file reference, separate remote consent. |
| Full AI | An operator-approved loopback Ollama model. This uses the same grounded selector today; no extra research, remote paid models, or unlimited plan implied. | None. |

The provider URLs come from GitBall's existing fixed HTTP adapter, not
from chat/user input. A local model must appear by exact name in the
operator-supplied approved_local_models collection. The only external pair is
openrouter-free / openrouter/free. [OpenRouter documents](https://openrouter.ai/openrouter/free)
the route as free at the time checked; limits and model availability can
change. Never silently route to a paid model. The local route uses
[Ollama's OpenAI-compatible protocol](https://docs.ollama.com/api/openai-compatibility)
on loopback; it does not start, install, or download any model.

## Verify offline Ollama before enabling

A loopback address is not proof of local inference: Ollama can forward to
cloud-hosted models. Local selection stays off until the trusted deployment
operator explicitly sets offline_ollama_attested=True in its own call code
(not in user settings). Before attesting:

1. Disable cloud models and web search using OLLAMA_NO_CLOUD=1 on the Ollama
   service, or disable_ollama_cloud=true in its server.json. Restart that
   service and confirm the startup log says Ollama cloud disabled: true.
2. Confirm the listener is on loopback, the allowed model is already
   installed from a trusted source, and outbound network access is blocked
   for the Ollama service (including proxies and IPv6), while loopback remains
   reachable. Validate the chosen model against benign synthetic input with
   this isolation active. Do not rely on a name check alone.
3. If any check fails, the host changes, or egress/cloud access is reopened,
   remove the attestation and use Sports Only until reverified.

See [Ollama's cloud-disable instructions](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features).
GitBall rejects recognizable cloud refs as an extra safeguard. The boolean
is an operator policy gate, not a runtime attestation or a network sandbox.

## Local, operator-owned configuration

Pass only a reference to LocalAISettings.parse, not a key. Example JSON:

    {
      "mode": "minimal-ai",
      "provider": "openrouter-free",
      "model": "openrouter/free",
      "credential": {"kind": "env", "name": "GITBALL_AI_KEY_OPERATOR"}
    }

Inject that environment variable through your private service environment,
not a terminal argument or a committed dotenv file. Only names in the
GITBALL_AI_KEY_ namespace are accepted; broad pre-existing API key variables
are not searched. A running service normally needs a restart to receive a
changed environment from its launcher. File references provide a simpler
operator-controlled rotation:

    {
      "mode": "minimal-ai",
      "provider": "openrouter-free",
      "model": "openrouter/free",
      "credential": {"kind": "file", "name": "router.key"}
    }

Set credential_root in the operator's application code to the absolute,
dedicated POSIX directory (typically mode 0700; never the repository, an
upload directory, or the document root). The directory and key file must
be owned by the service user. The regular singly-linked file must be owner-
only (e.g. 0600), contain one ASCII token optionally terminated with a
newline, and have no symlinked path component. Access is bounded and the
library refuses special files. This is local access control, not encrypted
hosted secret storage. Keep the machine private and avoid recording
environment or HTTP authorization headers in monitoring.

For rotation, replace the private file using an operator-owned atomic
rename. It is reread on the next eligible request. To disable external
inference, set Sports Only, remove the file or environment reference,
and revoke the key at the provider if appropriate. This does not undo a
request already in progress. Missing, invalid or revoked keys do not
cause fallback to any other model/key. There is no persistent key cache.

## Check configuration without contacting a model

From the GitBall checkout, using a local file with **references only**:

```sh
python3 -m gitball_ai_preflight < /private/gitball-ai.json
```

Use `{}` for the Sports Only default. The command accepts one UTF-8 JSON
object (up to 4 KiB), reports its allowed mode and provider, and lists
checks still required at runtime. It never reads credential files or the
credential environment, probes Ollama or OpenRouter, creates account or
quota state, enables a mode in the service, or prints model or credential
reference names. Exit 0 verifies the configuration format and policy only;
exit 2 means invalid input. A valid config does not confirm authentication,
offline isolation, inference availability, quota, or permission to send data.

## Integrate and verify

Use answer_local with the existing deterministic callback and a shared
DailyQuota (scope by validated private account ID where appropriate). It
returns the deterministic result before resolving credentials. Only on a
deterministic miss may AI rank explicitly cleared public-source evidence;
require operator enablement and an affirmative user opt-in. The external
route additionally requires explicit authorization to send the current
question and public candidate facts to that provider. Don't send chat
history, private quotes, linked chat IDs or private user preferences.
Never accept provider settings or a credential reference directly from a
message or a public connector tool.

A missing key requires no metered model attempt. Provider rejection, rate
limit or quota exhaustion leaves deterministic sports responses available.
For an unresolved query, None means show the regular no-answer response;
do not synthesize facts. Failed provider calls still consume an admitted
attempt. Errors do not include the key in output. Application quota is an
attempt counter, not a guarantee of provider availability, spend or model
behavior. See [cost and payment feasibility](../research/AI-COSTS.md).

Run the tests without a real key or external model:

    python3 -m unittest discover -s tests -p test_ai_local.py -v

The tests use a fake adapter for permission, environment/file rotation,
revocation, exhausted/denied requests, quotas and non-AI continuity.
No hosted key submission, encrypted hosted key storage, provider spend,
live inference, messaging transport or public distribution was tested.
