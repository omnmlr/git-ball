# Controlled pilot deployment

Use an isolated unprivileged user and keep credentials and state outside the checkout, with directory permissions 0700. A single instance per linked account is the safe default. Do not expose an inbound HTTP port for the WhatsApp client. An outbound-only pilot can use the Node client and Python engine on the same host. The WhatsApp user service is an illustrative template, not tested on a real host; match its command and environment to the adapter documentation before use.

- Pin the source commit and dependency lockfile; keep the sports-data cache separate from messaging account state.
- Do not treat a cloud budget alarm as a spending cap. No paid infrastructure is needed to run the local tests.
- Back up session state only to authorized encrypted storage, with strict access and retention; never put it in Git, chat, or environment diagnostics. Stop the process before taking a copy of file-based state. If linked access is withdrawn, do not restore old session credentials to evade that decision.
- Pilot telemetry: sample RSS/CPU, count authorized requests and skipped sends without body text, track provider age and error codes, and record candidate match event time versus observation time. A process benchmark does not establish WhatsApp network capacity.
- Disconnect from the phone’s linked-devices screen to end the pilot. Loss of the link, a suspension or policy restriction is an explicit stop, not an automatic account-replacement trigger.
