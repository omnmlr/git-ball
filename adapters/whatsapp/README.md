# WhatsApp pilot (experimental)

This adapter uses the unofficial [Baileys](https://github.com/WhiskeySockets/Baileys) client, pinned to the stable 7.2.3 release at development time. It is not WhatsApp's official API. Compatibility and account continuity are not guaranteed. Do not link a personal account, run a public service, or attempt to evade platform enforcement. Run only with the owner's explicit permission and the consent of test-group admins and participants. Check upstream releases and advisories again before running.

Prerequisites: Node.js 20+, Python 3 with the GitBall gateway configured, a POSIX machine with an operator-owned private directory outside the checkout, and exact authorized test-chat JIDs. Install from this folder with `npm ci --ignore-scripts`; if an audited dependency requires a setup step, inspect it instead of blindly enabling install scripts. No network activity is necessary to run `npm test`. Do not commit credentials, auth files, or chat identifiers.

```sh
node run.mjs --live --config /absolute/private/gateway.json \
  --session /absolute/private/gitball-wa-session --allow-chat YOUR_TEST_CHAT_JID
```

Initial authorized linking requires the additional `--pair` flag and a private physical terminal. A pairing QR is a temporary credential. Never share it or record terminal output. Remove the flag after linking. Keep the session on a private optionally disk-encrypted volume; files are locally permission-restricted, not separately encrypted. Run exactly one process per session. A crash can leave an empty `.gitball-session-lock` directory; remove it manually only after verifying there is no live process. Unlink the device through WhatsApp if no longer in use.

Direct chats can ask naturally. In a group, only bot mentions or replies to an outbound message this process remembers are handled. Reply-only addressing forgets earlier outputs after restart. Ignore history, own messages, unauthorized chats and stale events. No message archive is kept, and this adapter does not read group roster/admin data or send alerts. Group admin privileges are not inferred or passed to the gateway. A recoverable connection failure is retried with capped backoff; logout, replacement, or unknown close reasons stop the session rather than attempting relink. Authorization to connect is separate from installation and testing.

Run `npm test` for offline boundary and Python subprocess tests. Pinned package import and required exports were verified without opening a connection. Live protocol compatibility and end-to-end behavior in a consenting group still require separate qualification.
