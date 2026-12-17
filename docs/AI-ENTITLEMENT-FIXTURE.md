# Hosted AI entitlement rehearsal (offline)

GitBall's free sports functionality remains independent of AI plans. This
module is a vendor-neutral fixture for one future piece of optional hosted
AI: translating authorized subscription evidence into an expiring entitlement.
It is **not** a payment integration, checkout, real plan, account system,
metered usage allocator, public webhook or production feature gate. No actual
payments or provider calls are made.

## Reproduce

From the repository root:

    python3 -m unittest discover -s tests -p test_entitlements_fixture.py -v

Tests create ephemeral signing bytes, demo account/plan/subscription IDs, and
a private temporary SQLite file. They exercise first activation; the exact
expiry boundary; confirmed suspension, expiration and renewal; rejection of
an unknown account/mapping and a changed amount or currency; duplicate and
conflicting receipts across restart and concurrent workers; refusal of a
foreign database; and rollback of the entitlement if receipt persistence fails.
There is no CLI secret, provider credential, auth flow, receipt upload or SDK.

## Evidence and state

The caller supplies a trusted fixture clock, a one-to-one allowlist of demo
subscriptions to demo accounts and terms, and a dedicated random HMAC secret
that is used for fixtures only. Each signed event must say environment
**test** and match the exact local format. Verification is over the original
bounded UTF-8 bytes including formatting, with a GitBall fixture-only
signature domain. Duplicate keys and identity fields attributed to the payer
are rejected. The account identity, plan, currency and amount come from the
operator mapping, never from a public claim. The example NGN amount is a
test value, not a proposed selling price.

A distinct callback must advance the subscription's contiguous sequence.
A later receipt cannot change the status by replaying an older event.
Identical signed event bytes are idempotent; reusing an ID for different
bytes fails even if the new bytes are validly signed. A transition and its
receipt persist in one transaction. The fixture stores a hash of the demo
event ID and raw-body digest, not the callback, signature, or signing key.
Use a fresh fixture database when changing the operator map.

Only an explicitly active subscription still within its paid-through window
can mark hosted AI available. It expires exactly at the cutoff even if an
expiry event hasn't arrived. Suspended or expired is never active. Unknown
demo accounts remain unsubscribed. The read model reports sports access
regardless of subscription status; a real integration must keep the Sports
Only path independent of this module, not fail closed on every sports request
if the entitlement ledger is unavailable.

## Release limits

This fixture does not establish how any payment provider signs or sequences
events. A future sandbox adapter needs provider-approved test credentials,
verified account and environment separation, authentic provider events,
reconciliation of delays and out-of-order events, amount/currency/plan
qualification, refunds and revocations, isolated payer-to-account binding,
and a separate quota/cost gate. Provider adapter and production billing
remain out of scope; don't connect this fixture to a public endpoint or link
it to actual recipient identities.
