# Where to watch

Copy `viewing-registry.json` to operator-owned configuration. For each supported match and country, first check a broadcaster's official schedule or league announcement for that exact match in that territory, including package requirements. Add both redirect destinations' exact hosts to `approved_hosts` and a row to `entries`. Example below deliberately uses reserved example domains and synthetic match IDs. Do not put it in production.

```json
{
  "approved_hosts": ["watch.example", "schedule.example"],
  "entries": [{
    "fixture_id": "synthetic-42",
    "country": "NG",
    "service": "Example service · package required",
    "watch_url": "https://watch.example/match/42",
    "source_url": "https://schedule.example/match/42",
    "verified_at": "2026-12-01T15:00:00Z",
    "expires_at": "2026-12-02T23:00:00Z"
  }]
}
```

Use the exact fixture ID as issued by your selected provider. Refresh when coverage changes; replace configuration atomically and reload the application. Listings are suppressed outside their review window or in a different country; league-level availability does not prove a fixture is being shown. GitBall does not follow links, check login/subscription status, or fetch and verify the schedule automatically. Vet links (including redirects) before adding them. Keep this file writable by the deployment operator only.
