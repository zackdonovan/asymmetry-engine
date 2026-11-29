# Sequential decisions under uncertainty

Asymmetry Engine now has a research environment for repeated opportunity
decisions. Each week a policy can fund a feasible subset, probe the opportunity
regime, ask about preferences, or search for another opportunity. It can use
funded outcomes to revise its beliefs before the next week. The benchmark uses
a known latent simulator and compares policies on the same tapes.

The earlier findings remain in force. Expected-value optimization beat every
tested robust policy across all six fixed-allocation strata. Targeted querying
then reduced normalized regret by 5.19% against no-query EV in the fixed
allocation study, missed its 10% target, and raised regret under misspecified
likelihoods. [Fixed-allocation results](../RESULTS.md) ·
[Acquisition results](../acquisition/README.md)

## Reproduce

From the repository root with Python 3.12.14, NumPy 2.3.5 and Node v24.22.3:

```sh
python -m pip install -r research/requirements.txt
export OPENBLAS_NUM_THREADS=1
node --test tests/*.test.cjs
python research/sequential/validate.py
python research/sequential/study.py development
python research/sequential/summarize.py select
python research/sequential/study.py heldout
python research/sequential/summarize.py summarize
python research/sequential/transfer.py
```

[Protocol](PROTOCOL.md) · [Seed manifest](manifest.json) ·
[Frozen selection](selection.json) · [Independent checks](validation.json) ·
[Development episodes](development.jsonl.gz) ·
[Held-out episodes](heldout.jsonl.gz) · [Full results](summary.json)

Each raw line contains one episode with its common tape seed and results for
every policy. Calibration bins store count, summed probability and summed
binary outcomes. The 24-element `waves` array records regret, Brier loss,
posterior mean probe accuracy, posterior mean regime hazard and the probe
indicator in each week. Utility is net of acquisition fees. Total hours and
cash cover acquisition and funding. Subtract deployment hours and cash to
recover acquisition resource use. The summaries include paired intervals
for utility, regret, Brier and log loss, by scenario and in aggregate.

## Held-out results

The development-selected trained mixture with directed probes reduced mean
cumulative regret from **50.51 to 49.99** against historically calibrated
one-slot EVSI. The relative improvement was **1.04%** (95% paired CI **0.29%
to 1.78%**), below the **10% target**. The absolute reduction was 0.53 utility
points per episode (0.15 to 0.90). Mean realized utility moved from 91.76 to
92.15, a gain of 0.39 points (−0.16 to +0.99). Across 2,400 independent
episodes, 16 policies made 921,600 weekly decisions. All decisions respected
both resource caps. No cases were excluded. [Full results](summary.json)

| Scenario | Bayesian EV | Nominal EVSI | Nominal two-slot | Historical EVSI | Trained mixture with directed probes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Nominal | 48.79 | 40.63 | 39.17 | 42.50 | 43.07 |
| Reversed signal | 47.63 | 85.50 | 93.98 | 50.72 | 49.51 |
| Channel switch | 48.52 | 57.19 | 60.44 | 45.61 | 45.95 |
| Fast regime | 76.78 | 67.93 | 65.86 | 69.16 | 66.53 |
| Fast preference | 48.38 | 39.86 | 39.33 | 42.77 | 42.52 |
| Downside | 59.21 | 47.10 | 46.68 | 52.29 | 52.35 |
| Equal-weight mean | 54.89 | 56.37 | 57.58 | 50.51 | 49.99 |

The table reports cumulative regret in conditional expected utility points.
The primary policy reduced regret by 8.93% against no-query Bayesian EV and
35.40% against static exact EV, descriptively. The trained mixture without
directed probes scored 50.19. A uniform mixture without querying scored 54.44.
Thompson sampling scored 73.86. The two-slot uniform mixture scored 51.63
versus 51.69 at one slot. [All 16 policies](summary.json)

| Per-episode measure | Historical EVSI | Trained mixture with directed probes |
| --- | ---: | ---: |
| Brier score | .2254 | .2232 |
| Log loss | .6427 | .6383 |
| Reliability error, ten bins | .0053 | .0148 |
| Acquisition fees, utility points | 1.29 | 1.62 |
| Regime probes | 2.17 | 5.01 |
| Preference questions | .52 | .38 |
| Searches | 3.55 | 3.25 |
| Discovered opportunities funded | 1.87 | 1.72 |
| Total hours / cash | 81.16 / 67.87 | 82.98 / 66.74 |
| Realized utility per hour / cash | 1.13 / 1.35 | 1.11 / 1.38 |
| 95th-percentile cumulative regret | 86.76 | 84.93 |

- **Better probability scores came with worse reliability error.** The
  Brier score fell by .00212 (95% CI .00175 to .00249), and log loss fell
  by .00442 (.00366 to .00518). The reliability bins show more discrepancy
  between average predicted and observed success at the selected policy's
  forecast levels. Scheduled exploration had a slightly lower Brier score
  (.2228) and higher regret (56.96). Improving a prediction score alone
  did not pay for the extra probes. [Probability and spend metrics](summary.json)
- **Reliability learning lagged abrupt reversal.** Mean inferred probe
  reliability was .682 before the switch, .634 in the first six weeks after,
  and .563 in the final six, while the actual post-shift accuracy was .20.
  Second-half regret was 24.35 for the directed policy, 23.96 for historical
  EVSI, 21.85 for the one-slot uniform mixture and 36.84 for nominal EVSI.
  The uniform mixture never probed the regime in any held-out episode.
  It avoided the corrupt channel and learned using funded outcomes.
  The directed policy's clearest gains against historical EVSI were in
  fast-regime and always-reversed episodes. [Wave profiles and contrasts](summary.json)
- **Joint downside matters under the stated loss penalty.** In that stratum,
  the one-slot uniform mixture's risk-sensitive objective lowered mean
  regret from 60.11 to 58.36 versus its risk-neutral ablation and increased
  the fifth percentile of realized utility from −10.48 to +4.04.
  This is a matched-policy comparison under the same downside utility.
  [Downside results](summary.json)

The held-out simulator took 190 seconds on a shared Intel Xeon Platinum 8573C
with one BLAS thread. The development rows, selection and validation report
reproduced byte-for-byte in a clean exported tree. Resource efficiency is
undefined for a policy that never spends the corresponding resource, and
the summary records it as null.

## Exploratory transfer

A separate 720-episode suite uses mechanisms absent from historical fitting.
It combines reversal at an unannounced random week with a faster regime,
moves hidden draws outside the assumed search prior, or combines common
outcome shocks with fast preference drift and noisier elicitation. The
common-shock generator preserves marginal success probabilities while breaking
the filter's conditional independence assumption. With additive utility,
the marginal probabilities still suffice for exact oracle scoring.

| Transfer setting | Historical EVSI | Trained mixture with directed probes | Paired regret difference (95% CI) |
| --- | ---: | ---: | ---: |
| Reversal and fast regime | 59.98 | 59.59 | −0.40 [−1.74, +0.92] |
| Discovery prior shift | 38.36 | 38.17 | −0.20 [−1.24, +0.93] |
| Common outcomes and preference shift | 45.79 | 46.78 | +0.99 [−0.15, +2.11] |

The one-slot trained mixture without directed probes improved under combined
reversal and fast regime by 1.89 points [0.89, 2.93]. It lost in the other two
settings. Nominal EVSI led when the regime probe remained reliable, despite
misspecification elsewhere. Each setting has 240 independent paired episodes.
[Transfer code](transfer.py) · [Transfer rows](transfer.jsonl.gz) ·
[Transfer summary](transfer-summary.json)

## Validation

Independent bit-mask and scalar outcome enumeration verified 512 portfolio
cases across all four states, with maximum absolute error below 1e-15.
An unnormalized exhaustive reference verified 64 two-slot acquisition trees
to the same tolerance. Bayesian mass conservation, transitions and the ten
inherited Node tests passed. The inherited fixed-allocation and acquisition
validators also passed. Resource limits and the conditional oracle
bound were checked at every simulated policy decision.

## Scope

This benchmark uses a small catalog, known outcome likelihoods, synthetic
historical logs with adjudicated regimes, binary preferences and replenishing
budgets. Thompson sampling is a latent-state baseline. The planners value
information through the current deadline, so the exploration variants
approximate the value of improving subsequent decisions. The fixed simulator
class and equal scenario weights define the estimand. These experiments
measure performance in simulation. They give no estimate of human or
operational effectiveness.
