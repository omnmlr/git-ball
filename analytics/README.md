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

**What remains.** The stronger baseline, descriptive calibration and block sensitivity checks below extend the original experiment, but there is no formal significance test or independent holdout league. Roster/rest inputs, correlated scores and low-score adjustments such as [Dixon–Coles](https://doi.org/10.1111/1467-9876.00065) remain untested. Do not infer player quality or tactical causes from team results.

## Stronger baseline and calibration checks

```sh
(cd analytics && sha256sum -c SHA256SUMS)  # from the repository root
python3 analytics/reliability.py > /tmp/gitball-reliability.json
```

The same 1,140 matches now also have an Elo-style challenger with a
[Davidson draw term](https://doi.org/10.1080/01621459.1970.10481082).
For home strength ratio `s = 10**((home Elo + 65 − away Elo) / 400)`,
normalize weights `[s, ν√s, 1]`. Derive `ν = 2d/(1−d)` from the preceding
league draw rate, smoothed with a 3-in-12 prior. Clubs start at 1,500;
use K=20 and adjust against predicted win plus half the draw probability.
Constants are fixed, not selected by optimizing scores in this experiment. All
models predict a date's fixtures before updating on any of that day's scores;
those updates carry forward with no season reset. The original evaluation output
is unchanged. No odds, player data or retrospectively known lineup features are used.

| Model | 2023/24 log | 2024/25 log | 2025/26 log | Overall log | Overall Brier |
| --- | ---: | ---: | ---: | ---: | ---: |
| League frequency | 1.05663 | 1.08432 | 1.08391 | 1.07495 | .65094 |
| Elo–Davidson | .96673 | **.99691** | **1.02672** | .99679 | .59458 |
| Goal Poisson | **.95401** | 1.00273 | 1.02917 | **.99530** | **.59409** |

Lower is better. Reporting both models matters: Poisson beats Elo on
2023/24 but trails it in the other two seasons. Paired season-stratified
resampling of fixed 28-day blocks (11 per season, 3,000 repetitions, seed 5375)
gives Poisson minus Elo log loss **−.00148** (sampled percentile range
**−.01114 to +.00891**) and Brier **−.00049** (**−.00644 to +.00580**).
Both beat the weak league baseline in this sample, but the small pooled
difference isn't convincing evidence for choosing Poisson over Elo.
These are sensitivity ranges conditional on observed forecasts, not fitted
model confidence intervals: the models are not retrained in each resample,
team/season dependencies can extend beyond 28 days, and only one league is tested.

JSON includes per-class reliability bins with counts, mean forecast and observed
frequency. For example, across 295 matches in Poisson's lowest draw band,
its average draw probability was 16.50% versus 21.69% observed; the
.20–.40 band averaged 23.42% versus 25.44% observed across 845 matches.
Bins are descriptive and sample-size dependent, not post-hoc calibration or a
deployment threshold. The archive is a later snapshot, not proof of exactly
what was published on each prediction date. Use unseen competitions and
point-in-time archive vintages before qualifying a consumer forecast. This is
research only; no forecast is surfaced to a bot or production user.


## Frozen draw recalibration sensitivity

Run `python3 analytics/draw_calibration.py` after the same checksum-verified
archive preparation. The earlier reliability report suggested understated draw
probabilities. This exploratory follow-up asks whether **one fixed draw
log-odds offset** transfers over time. It does not tune a new match model.

After the existing 2022/23 warm-up, use only the 380 pre-update Poisson
forecasts and results from 2023/24 to fit an intercept to the binary
draw-versus-decisive log likelihood. Multiply draw odds by the resulting
**1.00976**, preserving the home/away probability ratio conditional on no draw.
Freeze it for both subsequent seasons (760 matches). The underlying team model
continues its existing prequential updates, never using same-day results;
only the recalibration intercept is frozen. The fit uses neither later test
outcomes nor any earlier warm-up outcomes directly.

| Test period | Draws observed | Original mean draw | Adjusted mean draw | Original log loss | Adjusted log loss |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2024/25 | 24.47% | 21.02% | 21.18% | 1.00273 | 1.00240 |
| 2025/26 | 27.37% | 22.46% | 22.63% | 1.02917 | 1.02870 |
| Pooled | 25.92% | 21.74% | 21.90% | 1.01595 | 1.01555 |

Pooled Brier changed from 0.60908 to 0.60885; lower is better. Binary draw
log loss improved by the same amount as multiclass log loss by construction:
the conditional home/away split is unchanged. The gain is descriptively tiny
and leaves a pooled draw gap of about four percentage points. This does **not**
qualify a production correction. The earlier analysis already inspected the
same seasons, so this chronological separation is not a pristine confirmatory
holdout. It is a one-league, later archival snapshot without point-in-time
publication timestamps. A separate, previously unseen league/season and frozen
preanalysis plan would be needed to test generalization. No forecasts are
exposed in the bot.
