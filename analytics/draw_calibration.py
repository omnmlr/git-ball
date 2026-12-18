"""Exploratory frozen draw recalibration on the existing EPL archive; no runtime use."""
import json
import math
from statistics import fmean

from evaluate import SEASONS, load, prediction_rows, score

FIT = 1  # 2023-24 only; 2022-23 warmed the existing Poisson model.
TEST = (2, 3)  # Later seasons only; never used to fit the offset.


def adjust(p, scale):
    """Multiply draw odds, preserving the home/away ratio given a decisive result."""
    weight = p[1] * scale
    divisor = p[0] + weight + p[2]
    return (p[0] / divisor, weight / divisor, p[2] / divisor)


def fit_scale(rows):
    draws = sum(y == 1 for _, y, _ in rows)
    if not 0 < draws < len(rows):
        raise ValueError("Fit season needs both draws and decisive results")
    # The log-likelihood derivative for a log-odds intercept is
    # observed draw count minus expected draw count. On this bracket the
    # expected count is increasing; refuse an effectively separated fit.
    def residual(intercept):
        return fmean(adjust(p, math.exp(intercept))[1] for _, _, p in rows) - draws / len(rows)

    low, high = -20.0, 20.0
    if not residual(low) < 0 < residual(high):
        raise ValueError("Fit could not bracket a finite draw odds adjustment")
    for _ in range(60):
        middle = (low + high) / 2
        if residual(middle) < 0:
            low = middle
        else:
            high = middle
    return math.exp((low + high) / 2)


def summarize(rows, scale):
    expected = [adjust(p, scale) for _, _, p in rows]
    losses = [score(p, y) for p, (_, y, _) in zip(expected, rows)]
    binary_losses = [-math.log(p[1] if y == 1 else p[0] + p[2])
                     for p, (_, y, _) in zip(expected, rows)]
    return {
        "n": len(rows),
        "draw_probability": fmean(p[1] for p in expected),
        "observed_draw_frequency": fmean(y == 1 for _, y, _ in rows),
        "binary_draw_log_loss": fmean(binary_losses),
        "multiclass_log_loss": fmean(loss[0] for loss in losses),
        "multiclass_brier": fmean(loss[1] for loss in losses),
    }


def report(rows):
    fitted = [r for r in rows if r[0] == FIT]
    later = {season: [r for r in rows if r[0] == season] for season in TEST}
    if not all(later.values()):
        raise ValueError("Both subsequent test seasons are required")
    scale = fit_scale(fitted)
    partitions = {SEASONS[s]: v for s, v in later.items()}
    partitions["pooled"] = [r for part in later.values() for r in part]
    return {
        "fit_season": SEASONS[FIT],
        "fit_n": len(fitted),
        "frozen_draw_odds_multiplier": scale,
        "test_only": {name: {"original": summarize(part, 1), "adjusted": summarize(part, scale)}
                      for name, part in partitions.items()},
    }


def main():
    rows = [(season, y, p) for _, season, _, _, y, _, p in prediction_rows(load())]
    print(json.dumps(report(rows), indent=2))


if __name__ == "__main__":
    main()
