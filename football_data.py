"""Opt-in football-data.org API v4 status feed; never turn delay into 'live'."""
from datetime import datetime, timezone
import json
import os
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler

URL = "https://api.football-data.org/v4/matches?status=LIVE"
SOURCE = "Football data provided by the Football-Data.org API (https://www.football-data.org/)"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def normalize_live(doc):
    rows = doc["matches"]
    if not isinstance(rows, list) or len(rows) > 300:
        raise ValueError("Invalid match collection")
    result = []
    for row in rows:
        if row.get("status") not in ("IN_PLAY", "PAUSED"):
            continue
        score = row.get("score", {}).get("fullTime", {})
        pair = (score.get("home"), score.get("away"))
        row_id = row["id"]
        if type(row_id) is not int or row_id <= 0:
            raise ValueError("Invalid match ID")
        clubs = [row[key]["name"] for key in ("homeTeam", "awayTeam")]
        if not all(isinstance(name, str) and 0 < len(name) <= 120 and name.isprintable() for name in clubs):
            raise ValueError("Invalid club")
        result.append({"id": row_id, "home": clubs[0], "away": clubs[1], "status": row["status"],
                       "score": pair if all(type(n) is int and n >= 0 for n in pair) else None})
    return result


def query(token):
    if not token or len(token) > 256 or not token.isascii() or not token.isalnum():
        raise ValueError("Configured provider token is unavailable")
    req = Request(URL, headers={"X-Auth-Token": token, "Accept": "application/json"})
    with build_opener(NoRedirect(), ProxyHandler({})).open(req, timeout=10) as res:
        data = res.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("Provider response exceeds size limit")
    return {"source": SOURCE, "observed_at": datetime.now(timezone.utc).isoformat(),
            "matches": normalize_live(json.loads(data)),
            "note": "Provider-reported statuses; freshness depends on plan and competition."}


if __name__ == "__main__":
    try:
        print(json.dumps(query(os.getenv("GITBALL_FOOTBALL_DATA_TOKEN", "")), ensure_ascii=False))
    except (ValueError, TypeError, KeyError, OSError, AttributeError):
        raise SystemExit("Could not read football-data.org; check plan, connectivity, and token locally.") from None
