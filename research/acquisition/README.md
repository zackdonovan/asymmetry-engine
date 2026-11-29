# Targeted information acquisition for fixed weekly allocation

This is the rank 3 experiment in the [research roadmap](../../ROADMAP.md), built
on the [fixed-allocation benchmark](../RESULTS.md). The earlier result stands.
Expected value had the lowest held-out mean regret of every tested robust
policy in all six strata. This experiment studies a different intervention.
It lets policies buy a signal before committing to a fixed plan.

## Reproduce the experiment

From the repository root, with Python 3.12.14 and Node 24.22.3:

```sh
python -m pip install -r research/requirements.txt
export OPENBLAS_NUM_THREADS=1
node --test tests/*.test.cjs
python research/acquisition/validate.py
python research/acquisition/study.py development
python research/acquisition/summarize.py select
python research/acquisition/study.py heldout
python research/acquisition/summarize.py summarize
```

[Protocol](PROTOCOL.md) · [Seeds and sample sizes](manifest.json) ·
[Frozen development selection](selection.json) · [Independent checks](validation.json) ·
[Development rows](development.jsonl.gz) · [Held-out rows](heldout.jsonl.gz) ·
[Full held-out summary](summary.json)

Each compressed JSON Lines row is one independently generated family. The
stratum and spawn key reproduce the case, truth support and signal menu using
the split's seed and pinned NumPy version. Results index query horizon and
policy. Each terminal leaf records the acquired query-response pairs, selected
candidate indices, fixed flex hours and marginal path probability. Slot
histories use query IDs 0–1 for preference and 2 onward for the corresponding
bet tests. Families integrate over latent truths and response paths exactly.
Random elicitation uses one seeded random ordering per family. The raw files
include machine-dependent milliseconds. The summary includes stratum and
aggregate regret intervals, worst-case and change metrics, query efficiency and
compute measures.

In a complementary-signal validation fixture, every one-step query has
negative net value. Two-step lookahead buys both signals and obtains exactly
0.22 points of expected net utility, matching independent exhaustive search.
This is a verification case outside the held-out generator.

## Held-out results

**The primary result missed the 10% target.** Over 4,800 frozen families,
expected normalized-regret reduction lowered one-slot mean cost-adjusted
normalized regret by **5.19%** versus no-query EV, the strongest equal-budget
baseline (paired 95% CI **4.27% to 6.10%**). The absolute reduction was
0.00213 (95% CI 0.00175 to 0.00251). It beat random elicitation, the strongest
query-using heuristic, by 32.05% (95% CI 30.64% to 33.45%). All policies had
access to the same resource limits and slots. Actual query spend varied.
All 57,600 held-out policy-family-horizon evaluations were feasible across
all reachable paths. [Full held-out summary](summary.json)

| One-slot stratum | EV | Random preference | Raw uncertainty | EVSI | Expected regret reduction | Lookahead |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Moderate | .04153 | .04684 | .07025 | .03760 | .03742 | .03760 |
| Noisy | .04165 | .05015 | .07726 | .04162 | .04117 | .04162 |
| Misspecified | .04313 | .05821 | .08514 | .05468 | .05569 | .05468 |
| Correlated | .03069 | .03645 | .05136 | .02576 | .02534 | .02576 |
| Uninformative | .04316 | .05261 | .07711 | .04316 | .04292 | .04316 |
| Cheap | .04360 | .04196 | .04657 | .02894 | .02886 | .02894 |
| Mixed cost | .04159 | .12891 | .12529 | .03735 | .03716 | .03735 |
| Unaffordable | .04315 | .04315 | .04315 | .04315 | .04287 | .04315 |
| Equal-weight mean | .04106 | .05729 | .07202 | .03903 | .03893 | .03903 |

Entries are cost-adjusted mean normalized regret. Lower is better.
One-slot lookahead and EVSI coincide by construction.

- **Signal quality and price mattered.** Against EV, one-slot expected
  regret reduction improved by 33.81% for cheap signals (95% CI 31.68%
  to 36.02%), 17.43% for correlated uncertainty (14.89% to 19.87%),
  and 10.64% for mixed costs (8.75% to 12.63%). Moderate improved by
  9.90% (8.39% to 11.49%). Noisy signals were rarely bought and the
  measured improvement was 1.14% (0.22% to 2.81%). Misspecification
  increased regret by 29.13% (25.83% to 32.41%). That stress test combined
  overconfidence with reversed directional accuracy. These stratum intervals
  are descriptive. [Stratum results](summary.json)
- **Buying information accounted for most of the primary gain.** Using the
  same normalized objective with a prior-only optimizer as the comparator
  leaves a one-slot gain of 0.00183 normalized regret (95% CI 0.00147 to
  0.00220). Cost-aware policies bought zero queries in the uninformative
  and unaffordable strata. The small expected regret reduction gains in
  those two strata came entirely from its normalized allocation objective.
  Blind querying increased regret when the queries were uninformative.
  [Matched-objective diagnostic](summary.json)
- **Tail regret worsened.** The selected contender and EV both reached
  a maximum normalized regret of 1.00. The contender's p95 of
  per-family worst-case normalized regret was 0.460 versus 0.414 for EV.
  Maximum raw regret was 17.79 versus 11.14 points. The primary mean gain
  therefore coexisted with worse downside on this support.
  [Worst-case results](summary.json)
- **Most opportunities were declined.** The selected policy bought 0.226
  queries per family on average, spending 0.031 hours and 0.099 cash units.
  A commitment set differed from no-query EV on 11.1% of paths. Holding the
  realized bill and objective fixed, the signal changed the plan on 17.8%
  of all paths, or 79.0% of queried paths. The policy saved a net 0.090
  raw points per query and 0.666 points per query hour versus EV.
  [Decision and efficiency results](summary.json)
- **Two-slot planning added limited aggregate value.** The selected
  contender lowered aggregate mean normalized regret by 6.17% versus EV
  (95% CI 5.13% to 7.18%). Exact lookahead and greedy EVSI had near-identical
  aggregate regret (0.03860 each when rounded), with a larger difference
  in the cheap stratum (0.02441 versus 0.02511). Lookahead used 77.1
  terminal solves per family on average compared with 17.2 for greedy
  EVSI. Median/p95 policy time was 4.04/7.68 ms versus 0.77/2.33 ms.
  One-slot expected regret reduction took 0.72/1.06 ms versus 0.075/0.117 ms
  for EV. Measured on Linux with an AMD EPYC 9V74 and one BLAS thread.
  Held-out end-to-end runtime was 98.4 s. [Runtime](heldout-runtime.json)

These results use a finite, synthetic preference and probability model,
synthetic elicitation responses, and small portfolios with two flexible
activities. They support studying well-calibrated, inexpensive signals.
The 10% aggregate target and the downside results do not support replacing
the fixed EV default on this evidence.
