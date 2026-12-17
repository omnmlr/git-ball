# Historical team-strength experiment

**What this tests.** Can a simple team-history model forecast historical English Premier League match outcomes better than the expanding league-wide home/draw/away proportions? This is an offline match forecast comparison, not a betting feature, real-time service, player rating or experimental proof that the same approach generalizes.

From this directory, with Python 3.10+ and curl:

```sh
sh fetch-data.sh
python3 -m unittest -v
python3 evaluate.py > reproduced.txt
diff -u results.txt reproduced.txt
```

The data come from the [public-domain OpenFootball dataset](https://github.com/openfootball/football.json/tree/254520874b77d916d77ce64888e7889963b4efc6) at commit `254520874b77d916d77ce64888e7889963b4efc6`, four files `{2022-23,2023-24,2024-25,2025-26}/en.1.json`. Checksums are verified before parsing. [Source and license](https://github.com/openfootball/football.json); raw data need not be checked into GitBall.

- **Baseline:** expanding home/draw/away counts with a one-count smoothing prior.
- **Model:** independent Poisson goal counts (0–20 renormalized), with league-wide home and away means and each club's venue-normalized historical attack and defensive factors. Factors shrink toward 1.0 with a fixed 12-game prior. Newly promoted clubs without observations begin at 1.0 rather than borrowing undisclosed features.
- **Protocol:** 2022–23 warm-up. Predict each subsequent match before using results from that date; update from completed matches on earlier dataset dates only. The model updates online during evaluation. The full historical archive was fetched in one snapshot; this is not a point-in-time reconstruction of when a revision became available.
- **Scores:** average negative log probability of the actual result and unscaled multiclass Brier score; lower is better. The model improved average log loss from 1.074952 to 0.995302 and Brier from 0.650941 to 0.594086 across 1,140 games, with direction consistent in each season and gains shrinking in later seasons. Exact results are in `results.txt`. This is an exploratory chronological holdout, not a preregistered or independent validation.

**What remains.** No market baseline, no separate calibration or significance test, no other leagues, no roster/rest/competition inputs, equal weight per historical game, and no modelling of correlated scorelines. A next experiment should compare against a stronger Elo baseline on unseen competitions or seasons, add chronological calibration and block-wise uncertainty, and consider low-score corrections such as [Dixon–Coles](https://doi.org/10.1111/1467-9876.00065). Do not infer player quality or tactical causes from team results.
