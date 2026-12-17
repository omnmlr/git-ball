"""Prequential evaluation of 1/X/2 distributions on Premier League results."""
import hashlib
import itertools
import json
import math
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEASONS = ("2022-23", "2023-24", "2024-25", "2025-26")


def load():
    manifest = dict(line.split()[::-1] for line in (ROOT / "SHA256SUMS").read_text().splitlines())
    games = []
    for i, season in enumerate(SEASONS):
        rel = f"data/{season}.json"
        content = (ROOT / rel).read_bytes()
        if hashlib.sha256(content).hexdigest() != manifest[rel]:
            raise ValueError(f"Digest mismatch: {rel}")
        raw = json.loads(content)["matches"]
        assert len(raw) == 380, season
        for match in raw:
            score = match["score"]
            score = score["ft"] if isinstance(score, dict) else score
            a, b = score
            day = date.fromisoformat(match["date"])
            assert a >= 0 and b >= 0
            games.append((day, i, match["team1"], match["team2"], a, b))
    assert len(set((g[1], g[2], g[3]) for g in games)) == len(games)
    return sorted(games)


def outcome(a, b):
    return 0 if a > b else 1 if a == b else 2


def poisson(rate):
    p = [math.exp(-rate)]
    for n in range(1, 21):
        p.append(p[-1] * rate / n)
    return p


def distribution(home, away):
    p = [0.0] * 3
    for i, a in enumerate(poisson(home)):
        for j, b in enumerate(poisson(away)):
            p[outcome(i, j)] += a * b
    return [x / sum(p) for x in p]


def score(p, y):
    return (-math.log(p[y]), sum((v - (i == y)) ** 2 for i, v in enumerate(p)))


def prediction_rows(games):
    """Yield dated out-of-sample distributions before updating on that date."""
    hist = Counter()
    goals = [0, 0]
    team = defaultdict(lambda: [0, 0.0, 0.0])  # games, goals for and against, venue-normalized
    for _, batch in itertools.groupby(games, key=lambda g: g[0]):
        batch = list(batch)  # no same-day information enters the forecasts
        n = sum(hist.values())
        means = [(goals[0] + 15) / (n + 10), (goals[1] + 12) / (n + 10)]
        for day, season, h, a, x, y in batch:
            if season == 0:
                continue
            hp, ap = team[h], team[a]
            shrink = 12  # fixed prior toward league-average for new teams
            ha, hd = [(v + shrink) / (hp[0] + shrink) for v in hp[1:]]
            aa, ad = [(v + shrink) / (ap[0] + shrink) for v in ap[1:]]
            model = distribution(means[0] * ha * ad, means[1] * aa * hd)
            base = [(hist[i] + 1) / (n + 3) for i in range(3)]
            result = outcome(x, y)
            yield day, season, h, a, result, base, model
        for _, _, h, a, x, y in batch:
            hist[outcome(x, y)] += 1
            goals[0] += x
            goals[1] += y
            for club, gf, ga in [(h, x / means[0], y / means[1]), (a, y / means[1], x / means[0])]:
                stats = team[club]
                stats[0] += 1
                stats[1] += gf
                stats[2] += ga


def evaluate(games):
    rows = defaultdict(list)
    for _, season, _, _, result, base, model in prediction_rows(games):
        rows[SEASONS[season]].append(score(base, result) + score(model, result))
    return rows


def main():
    results = evaluate(load())
    results["overall"] = list(itertools.chain.from_iterable(results.values()))
    print("sample    matches   base log    base Brier   model log   model Brier")
    for label, rows in results.items():
        means = [sum(col) / len(rows) for col in zip(*rows)]
        print(f"{label:9} {len(rows):7}   " + "    ".join(f"{m:.6f}" for m in means))


if __name__ == "__main__":
    main()
