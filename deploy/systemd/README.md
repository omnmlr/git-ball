# Opt-in GitBall sports data timer

Use this system service on a dedicated Linux GitBall staging host. It starts
**no** inbound listener, WhatsApp client, AI model, account process, or paid
service. It is not installed or enabled by GitBall. Keep it disabled until an
operator approves contact attribution and polling of the selected competition.

1. Put an audited checkout under `/opt/gitball/current`, readable but not
   writable by the service. Verify that `/usr/bin/python3` can import standard
   library SQLite and zoneinfo. The unit uses the repository's existing
   [OpenLigaDB polling rules](../../research/OPENLIGADB-POLLING.md).
2. Copy the example to a root-owned `/etc/gitball/openligadb.env` with mode 0600.
   Set the actual season and matchday. Put a monitored **operator contact email**
   there, not an API key. It is sent in the OpenLigaDB User-Agent by design.
3. With explicit authorization, install these two units, run
   `systemd-analyze verify gitball-openligadb.service gitball-openligadb.timer`,
   reload systemd, and enable the timer. The timer asks if a request is due
   about every 30 seconds; the SQLite scheduler, not the timer, enforces provider
   request pacing and backoff. Maintain exactly one state database and polling
   instance for the selected league.
4. Read the service journal for result codes without requesting message bodies
   or dumping configuration. The provider writes no auth secrets in the output.
   Bring the service down if stale status persists unexpectedly or the provider
   changes its terms. Do not run the old one-shot or another unmanaged poller.
5. Disable the timer and stop the service before handover or rollback.
   Preserve the private state and lease window across restarts, and follow the
   linked guide when changing rounds. The exported snapshot is football data
   only. Inspect it in the service's private staging boundary or expose a
   deliberately scoped copy to authorized readers; do not grant access to the
   service's SQLite database or reuse its state for WhatsApp session material.

The unit limits memory, CPU and process count under systemd and stores data
under a private service-owned state directory, independent of other projects.
Syntax and timer calendar can be checked locally; a real system-service run is
still required on the chosen staging host.
