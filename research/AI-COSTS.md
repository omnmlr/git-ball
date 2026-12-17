# Optional AI and billing: decision notes

Checked against provider documentation on December 17, 2026. No account,
service, credentials, paid resource, inference request, or payment was created.
These are preparation notes, not a live pricing offer or measured inference benchmark.

## Keep football independent of model availability

- **Sports Only (default):** local deterministic data and rendering. Never
  spend an AI allowance on an already answered sports query.
- **Minimal AI (opt-in):** select from independently retrieved, public
  evidence. Today the stand-alone ranking module supports Ollama's
  [loopback OpenAI-compatible API](https://docs.ollama.com/api/openai-compatibility)
  and the explicit `openrouter/free` route. This feature is not wired into a
  transport by default. Output is an existing evidence ID or no answer, never
  a model-written score, rumor or sports fact.
- **Full AI / BYOK (future):** select from approved provider/model pairs;
  more reasoning only after authorization. Keep hosted credentials out of
  chat, GitHub, prompts and logs. A production setup needs an authenticated
  secrets interface, encryption with separately managed keys, per-account
  owner checks, revocation, deletion and audit. No hosted secret storage,
  payment endpoint or subscription is implemented here.

At the integration boundary, pass a deterministic answer callback first with
`answer_with_optional_ranking`. Bind a `DailyQuota` to a verified, namespaced
account/transport ID with `for_actor(..., secret=..., maximum=...)`. Use the
same operator cap, database, and dedicated random key across all workers.
Keep the database in an operator-only directory, separate from public app files;
persist a stable key outside the database. The HMAC pseudonyms are linkable
within that deployment and are not anonymization. Do not accept a client-
provided quota bucket. UTC-day attempts consume global and actor allowance
atomically before contacting a model; refused actor attempts and caught DB
failures don't borrow capacity from other users. Provider failures consume
admitted attempts. Rotate/prune retained quota rows under operator control;
this is an attempt guard, not a provider cost limiter or a subscription ledger.

## What's actually free?

| Option | Valid evaluation path | Decision |
| --- | --- | --- |
| [Local Ollama](https://docs.ollama.com/api/openai-compatibility) | Run an existing model on an operator-owned host after checking its license. No API fee; compute/memory and power are not free. | Predictable private development route. No benchmark claimed. |
| [OpenRouter free models](https://openrouter.ai/collections/free-models) | Provider documents 20 requests/minute and 50/day without a credit purchase for free variants; failed attempts count. Use only the explicitly free router/key. | An opt-in trial, not a production pool. Do not silently change to `openrouter/auto` or paid fallbacks. |
| [GroqCloud](https://console.groq.com/docs/rate-limits) | Free-tier limits differ by model/account; measure actual headers with an authorized test key. [Paid tier is separate](https://console.groq.com/docs/billing-faqs). | Candidate for controlled comparisons; no model/region/limit guarantee. |
| [Cloudflare Workers AI](https://developers.cloudflare.com/workers-ai/platform/pricing/) | 10,000 Neurons/day of included allocation; some [models require Workers Paid](https://developers.cloudflare.com/changelog/post/2026-07-28-models-require-workers-paid/). | Verify the exact model and free-only account before use; no deployment or plan change. |
| [AWS Bedrock](https://docs.aws.amazon.com/bedrock/latest/userguide/gateway-spend.html) | Published on-demand token rates; credit applicability varies. | Not assumed free. Do not enable or call it on the owner's account without verified coverage and authorization. |

For a real comparison: use a labeled, synthetic/public football set, record
selected evidence ID accuracy, unsafe/missing claims, p50/p95 latency, timeouts,
retry count, actual billed context/output/reasoning, and fallback behavior.
Do not log prompts or raw keys. Do not retry by spending on another provider
without user consent and a fresh eligible reservation.

## Back-of-envelope allowances (not subscriptions)

Use dollars per request = `(in_tokens * input_per_million + out_tokens *
output_per_million) / 1_000_000`. Use direct model pricing cards (the older
bulk listing may lag) and assume uncached input. Count reasoning in the
output budget where billed, and budget for retry attempts too.

| Example request, not a measured workload | Documented rate/1M input, output | Cost/request | Allowance example |
| --- | --- | ---: | ---: |
| 1,200 input + 200 output, [GPT-OSS 20B](https://console.groq.com/docs/model/openai/gpt-oss-20b) | $0.17, $0.36 | $0.000276 | 100: $0.02760 |
| 3,500 input + 1,000 output, [GPT-OSS 120B](https://console.groq.com/docs/model/openai/gpt-oss-120b) | $0.33, $0.71 | $0.001865 | 50: $0.09325 |

Illustrative 100 + 50 requests total **$0.12085** before taxes, retries,
hosting, connectors, support, payment fees, and FX. If prompts or reasoned
output double, assume corresponding token cost rises rather than promising
unlimited use. A **₦1,500** Nigerian local payment example nets **₦1,477.50**
before other costs at [Paystack's published local rate](https://paystack.com/pricing)
(1.5%, with its fixed fee waived below ₦2,500). This is a sensitivity-test
price, not a recommendation to charge that amount. Measure cost and evaluate
actual FX and fees before drawing margin conclusions. Reserve capped token
budget up front, settle actual known usage, and fail closed under unknown or
uncapped pricing. Never attach paid AI admission to football access.

## Sandbox-only payment path

Evaluate [Paystack test subscriptions](https://paystack.com/docs/v2/payments/recurring/subscriptions/quickstart)
for Nigeria and [Flutterwave test mode](https://developer.flutterwave.com/docs/testing)
with [payment plans](https://developer.flutterwave.com/docs/recurring-payments/payment-plans)
as another option. [Stripe subscription simulation](https://docs.stripe.com/billing/testing/test-clocks/simulate-subscriptions)
is a potential international option conditional on merchant-country eligibility
and operator authorization. Prefer a provider-hosted checkout. Confirm actual
settlement currency and supported recurring methods separately. No live
credentials, real cards, payments, or contracts for development.

Future billing adapter gates: distinguish test/live database and tokens; require
provider-verified payment for the specific customer/currency/plan before
granting a paid window; authenticate webhook bytes and deduplicate provider
event IDs; tolerate reordered deliveries and expired or refunded windows;
give users explicit cancellation and deletion. A checkout redirect or a
client-reported success does not grant an entitlement. Keep AI optional even
in the active, exhausted, canceled, and failed-payment cases.
