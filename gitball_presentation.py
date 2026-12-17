"""Portable score cards, brand copy and opt-in regional broadcast listings."""

from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path
import re
from urllib.parse import urlsplit


def _text(value: str, limit: int) -> str:
    if not isinstance(value, str):
        raise ValueError("expected text")
    value = " ".join(value.split())
    if not value or len(value) > limit or any(not c.isprintable() for c in value):
        raise ValueError("invalid presentation text")
    return value


def _https(value: str, hosts: tuple[str, ...] | None = None) -> str:
    if not isinstance(value, str) or len(value) > 2048 or "\\" in value or any(c.isspace() or ord(c) < 33 for c in value):
        raise ValueError("expected safe HTTPS URL")
    u = urlsplit(value)
    if u.scheme != "https" or not u.hostname or u.username is not None or u.password is not None or u.port not in (None, 443):
        raise ValueError("expected safe HTTPS URL")
    if hosts is not None and u.hostname not in hosts:
        raise ValueError("viewing host not approved by operator")
    return value


@dataclass(frozen=True)
class Brand:
    website: str | None = None
    repository: str = "https://github.com/omnmlr/git-ball"

    def footer(self) -> str:
        repo = _https(self.repository)
        primary = _https(self.website) if self.website else repo
        return f"Powered by GitBall ⚽ {primary}\nFree and open source · Leave a star: {repo}"


def render_score_svg(home, away, score, *, competition, watermark="GitBall") -> str:
    home, away, competition, watermark = [_text(x, n) for x, n in zip(
        (home, away, competition, watermark), (80, 80, 80, 24), strict=True)]
    if not isinstance(score, (tuple, list)) or len(score) != 2 or any(type(i) is not int or not 0 <= i <= 999 for i in score):
        raise ValueError("score must contain two nonnegative integers (0–999)")
    label = escape(f"{competition}: {home} {score[0]} – {score[1]} {away}")
    def short(x, maxlen):
        return escape(x if len(x) <= maxlen else x[:maxlen-1].rstrip() + "…")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="608" viewBox="0 0 1080 608" role="img" aria-labelledby="title">
<title id="title">{label}</title>
<rect width="1080" height="608" fill="#100e16"/>
<path d="M0 0H14V608H0Z" fill="#a68aff"/>
<path d="M64 125H1016M64 491H1016" stroke="#453657" stroke-width="2"/>
<path d="M540 151V467M96 322H984" stroke="#2d2639" stroke-width="2"/>
<g font-family="DejaVu Sans,Arial,sans-serif">
<text x="68" y="87" fill="#b79fff" font-size="26" font-weight="bold" letter-spacing="1.5">{short(competition.upper(), 52)}</text>
<text x="1012" y="87" text-anchor="end" fill="#f4f0fb" font-size="25" font-weight="bold">{escape(watermark)}</text>
<g fill="#faf8ff" font-weight="bold" font-size="128" text-anchor="middle">
<text x="298" y="299">{score[0]}</text><text x="782" y="299">{score[1]}</text>
</g>
<g fill="#f4f0fb" font-weight="bold" font-size="30" text-anchor="middle">
<text x="298" y="409">{short(home, 21)}</text><text x="782" y="409">{short(away, 21)}</text>
</g>
<text x="68" y="552" fill="#b79fff" font-size="23">MATCH SCORE</text>
<text x="1012" y="552" fill="#aea6b9" font-size="23" text-anchor="end">FREE &amp; OPEN SOURCE</text>
</g></svg>'''


def _time(value) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timestamp required")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timezone required")
    return parsed


def _country(value) -> str:
    if not isinstance(value, str) or not re.fullmatch("[A-Z]{2}", value):
        raise ValueError("country must be a two-letter ISO code")
    return value


@dataclass(frozen=True)
class ViewingListing:
    fixture_id: str
    country: str
    service: str
    watch_url: str
    source_url: str
    verified_at: datetime
    expires_at: datetime
    enabled: bool = True

    def status(self, at: datetime) -> str:
        if at.tzinfo is None or at.utcoffset() is None:
            raise ValueError("timezone required")
        if not self.enabled:
            return "disabled"
        if at < self.verified_at:
            return "not-yet-in-window"
        if at >= self.expires_at:
            return "expired"
        return "active"


VIEWING_MAX_BYTES = 131072


class ViewingRegistry:
    """Load operator-reviewed listings; never infer coverage or follow URLs."""
    def __init__(self, entries: tuple[ViewingListing, ...]):
        self._entries = entries

    @classmethod
    def load(cls, path: str | Path):
        # Atomic file replacement by the operator prevents partial reload reads.
        return cls.parse(cls.read_raw(path))

    @staticmethod
    def read_raw(path: str | Path):
        with Path(path).open("rb") as handle:
            raw = handle.read(VIEWING_MAX_BYTES + 1)
        if len(raw) > VIEWING_MAX_BYTES:
            raise ValueError("viewing registry exceeds size limit")
        return raw

    @classmethod
    def parse(cls, raw: bytes):
        if len(raw) > VIEWING_MAX_BYTES:
            raise ValueError("viewing registry exceeds size limit")
        doc = json.loads(raw)
        if not isinstance(doc, dict) or not isinstance(doc.get("entries"), list):
            raise ValueError("expected viewing registry entries")
        hosts = doc.get("approved_hosts")
        if not isinstance(hosts, list) or any(not isinstance(h, str) or not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", h) for h in hosts):
            raise ValueError("expected exact lowercase host allowlist")
        entries = []
        seen = set()
        for row in doc["entries"]:
            if not isinstance(row, dict):
                raise ValueError("expected viewing listing object")
            enabled = row.get("enabled", True)
            if type(enabled) is not bool:
                raise ValueError("listing enabled must be a boolean")
            listing = ViewingListing(_text(row.get("fixture_id"), 150), _country(row.get("country")),
                _text(row.get("service"), 80), _https(row.get("watch_url"), tuple(hosts)),
                _https(row.get("source_url"), tuple(hosts)), _time(row.get("verified_at")),
                _time(row.get("expires_at")), enabled)
            key = (listing.fixture_id, listing.country, listing.service)
            if key in seen or listing.verified_at >= listing.expires_at:
                raise ValueError("duplicate listing or invalid review window")
            seen.add(key)
            entries.append(listing)
        return cls(tuple(entries))

    @property
    def entries(self):
        return self._entries

    def lookup(self, fixture_id, country, *, now=None):
        country = _country(country)
        at = now if now is not None else datetime.now(timezone.utc)
        if at.tzinfo is None or at.utcoffset() is None:
            raise ValueError("timezone required")
        return tuple(e for e in self._entries if e.fixture_id == fixture_id and
                     e.country == country and e.status(at) == "active")
