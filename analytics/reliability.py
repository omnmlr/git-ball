"""Chronological Premier League benchmark: stronger baseline and reliability diagnostics."""
import itertools
import json
import math
import random
from collections import Counter, defaultdict

from evaluate import SEASONS, load, outcome, prediction_rows, score

LABELS = ("league_frequency", "elo_davidson", "poisson")
OUTCOMES = ("home", "draw", "away")


def elo_predictions(games):
    """Yield pre-update Elo-Davidson probabilities; freeze state across each match day."""
    rating = defaultdict(lambda: 1500.0)
    counts = Counter()
    for _, group in itertools.groupby(games, key=lambda g: g[0]):
        day_games = list(group)
        draw_rate = (counts[1] + 3) / (sum(counts.values()) + 12)
        draw_weight = 2 * draw_rate / (1 - draw_rate)
        changes = defaultdict(float)
        for day, season, h, a, x, y in day_games:
            home = 10 ** ((rating[h] + 65 - rating[a]) / 400)
            raw = (home, draw_weight * math.sqrt(home), 1.0)
            total = sum(raw)
            p = tuple(x / total for x in raw)
            result = outcome(x, y)
            if season:
                yield (day, season, h, a, result), p
            expected = p[0] + 0.5 * p[1]
            delta = 20 * ((1.0, 0.5, 0.0)[result] - expected)
            changes[h] += delta
            changes[a] -= delta
        for club, delta in changes.items():
            rating[club] += delta
        counts.update(outcome(x, y) for _, _, _, _, x, y in day_games)


def aligned(games):
    ordered = sorted(games)
    for item, elo in zip(prediction_rows(ordered), elo_predictions(ordered), strict=True):
        day, season, home, away, result, league, poisson = item
        identity, probabilities = elo
        if identity != (day, season, home, away, result):
            raise ValueError("Forecast rows do not align")
        yield day, season, result, dict(zip(LABELS, (league, probabilities, poisson)))


def reliability(rows, label, bins=5):
    """Per-class equal-width probability bins; finite-sample description only."""
    buckets = [[[] for _ in range(bins)] for _ in OUTCOMES]
    for _, _, y, forecasts in rows:
        for i, p in enumerate(forecasts[label]):
            buckets[i][min(int(p * bins), bins - 1)].append((p, y == i))
    result = {}
    for name, category in zip(OUTCOMES, buckets):
        result[name] = []
        for i, bucket in enumerate(category):
            if bucket:
                n = len(bucket)
                result[name].append({"lower": i / bins, "upper": (i + 1) / bins, "n": n,
                                     "mean_p": sum(x for x, _ in bucket) / n,
                                     "observed": sum(o for _, o in bucket) / n})
    return result


def paired_blocks(rows, candidate, comparator, repeats=3000, seed=5375):
    """Resample 28-day blocks within each season; use paired losses on the same games."""
    first = {}
    by_season = defaultdict(lambda: defaultdict(lambda: [0, 0.0, 0.0]))
    for day, season, result, forecasts in rows:
        first.setdefault(season, day)
        block = by_season[season][(day - first[season]).days // 28]
        a, b = score(forecasts[candidate], result), score(forecasts[comparator], result)
        block[0] += 1
        block[1] += a[0] - b[0]
        block[2] += a[1] - b[1]
    groups = [list(values.values()) for values in by_season.values()]
    if not groups or repeats < 2:
        raise ValueError("Paired blocks need data and at least two resamples")
    rng = random.Random(seed)
    values = [[], []]
    for _ in range(repeats):
        sample = [rng.choice(group) for group in groups for _ in group]
        n = sum(x[0] for x in sample)
        for i in range(2):
            values[i].append(sum(x[i + 1] for x in sample) / n)
    denom = sum(x[0] for group in groups for x in group)
    answer = {"blocks_per_season": {SEASONS[s]: len(v) for s, v in by_season.items()}}
    for i, metric in enumerate(("log_loss", "brier")):
        v = sorted(values[i])
        answer[metric] = {"difference": sum(x[i + 1] for group in groups for x in group) / denom,
                          "p025": v[int(.025 * repeats)], "p975": v[int(.975 * repeats)]}
    return answer


def report(games):
    rows = list(aligned(games))
    if not rows:
        raise ValueError("No held-out matches")
    by_season = defaultdict(list)
    for row in rows:
        by_season[SEASONS[row[1]]].append(row)
    by_season["overall"] = rows
    out = {"matches": len(rows), "descriptive_scores": {}, "calibration": {}}
    for label in LABELS:
        per_season = {}
        for name, part in by_season.items():
            scores = [score(p[label], y) for _, _, y, p in part]
            per_season[name] = {"n": len(scores), "log_loss": sum(r[0] for r in scores) / len(scores),
                                "brier": sum(r[1] for r in scores) / len(scores)}
        out["descriptive_scores"][label] = per_season
        out["calibration"][label] = reliability(rows, label)
    out["paired_block_sensitivity"] = {
        f"{x}_minus_{y}": paired_blocks(rows, x, y)
        for x, y in (("elo_davidson", "league_frequency"), ("poisson", "league_frequency"),
                     ("poisson", "elo_davidson"))
    }
    return out


if __name__ == "__main__":
    print(json.dumps(report(load()), indent=2))
