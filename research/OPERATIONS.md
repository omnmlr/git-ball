# Operations and funding

**Start at $0 incremental local cost.** Local fixture and historical tests are not round-the-clock hosting. Avoid cloud deployment until provider terms, raw-message handling and unit costs are understood. A separate single instance, SQLite and encrypted off-machine backups are plausible for staging; measure actual process RSS, end-to-end latency, provider delay and recovery before calling it production capacity.

## 30-day sensitivity (not a load test)

Assumptions: three text replies per daily active user per day, ten sends per active group, 2 kB text, 250 kB graphic on 5% of sends. Figures exclude retries, inbound traffic, protocol overhead, data licenses, LLMs, delivery charges, tax and operators.

| Daily active users / groups | Sends/day | Payload GB/month | Candidate Lightsail + snapshot/month |
| --- | ---: | ---: | ---: |
| 100 / 10 | 400 | 0.17 | $7.10 |
| 1,000 / 50 | 3,500 | 1.52 | $12.50 |
| 10,000 / 250 | 32,500 | 14.14 | $25.25 |

Resource candidates are 1/2/4 GB instances and 2/10/25 GB of snapshot storage, using [Lightsail regional bundle prices](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-bundles.html) and [snapshot pricing](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-faq-snapshots.html), not measured sizing. Six hours polling every 30s plus 18 hours polling every 15m yields 792 aggregated requests/day, or 7,920 for ten separately polled competitions. Rights and provider quota are more likely to bind first than text payload size. [AWS Budget alerts](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html) are delayed notifications, not hard caps. [Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) is availability- and reclamation-dependent.

## AWS Activate readiness

[AWS Activate](https://aws.amazon.com/startups/credits/) Founders starts at $1,000; select offers can reach $5,000. Portfolio up to $200,000 requires an eligible provider Org ID and is not an entitlement. Verify pre-Series B, age of company, paid-tier AWS account and earlier awards or eligibility for a higher request. The [application guide](https://aws.amazon.com/aws-startups/learn/applying-for-aws-activate-credits-a-step-by-step-guide/) calls for a working company website and matching business email. SpiderzAI's domain/email are relevant only if GitBall actually belongs to the applicant. No Nigeria exclusion was found in core published criteria, and no approval or account access is inferred. Credits expire and have [exclusions](https://aws.amazon.com/awscredits/). No infrastructure was provisioned, no credits consumed and no application submitted.

## Sustainable free access

[GitHub Sponsors](https://docs.github.com/en/sponsors/getting-started-with-github-sponsors/about-github-sponsors) lists Nigeria, subject to actual onboarding, tax/banking and approval. [Paystack pricing](https://support.paystack.com/en/articles/2130306) is local 1.5% plus ₦100 with the flat fee waived below ₦2,500 and a ₦2,000 cap; [international collection](https://support.paystack.com/en/articles/2127682) has approval/category restrictions. Confirm the donation use case before adopting. Buy Me a Coffee did not list Nigeria for payout in the checked policy; Ko-fi's actual Nigerian payout path wasn't verified.

A hypothetical $5 net CPM needs 1,420/2,500/5,050 opted-in impressions to cover only the infrastructure above; it is not a market forecast. Try direct sponsors only after repeat community use. Default ads off. Let group admins opt into a plainly marked contextual slot in an on-demand digest, max once a day per group, none in DMs or goal alerts, no tracking pixels or behavioral targeting. Offer donations and stars through a voluntary support command, not by limiting features. Early measures are accurate answers, first-week group return, organic invites, and alert opt-outs.
