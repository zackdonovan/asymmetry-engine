# Allocation experiment results

**Rank 1 cleared the tested small-case numerical gate. Rank 2 missed the decision-quality gate.** Exact expected value (EV) had the lowest held-out mean normalized regret in all six synthetic strata. In the preregistered moderate-shift comparison, shared-factor minimax regret increased mean normalized regret by **20.1%** over EV (95% paired family-bootstrap interval **9.1% to 32.7% higher**). The roadmap target was at least a 10% reduction. The planning comparison supports retaining EV as the default in this synthetic setting.

## Solver validation

The audited fixture reproduced the central winner's adaptive worst score of −0.03744 points and a worst score of −0.14165 when executing the displayed flexible split against the same adaptive fallback. The fixed research policy uses the same allocation during scoring and execution, with an unconditional fixed fallback. Across held-out moderate families the legacy downside winner's reported worst score exceeded its executable score by more than 1e-8 in 54.8% of cases, with a mean difference of 0.0615 and a maximum difference of 0.2478 points. This gap measures the allocation discrepancy under a common adaptive fallback.

| Validation check | Cases | Largest absolute error |
| --- | ---: | ---: |
| Box-simplex extrema vs. HiGHS | 1,024 | 4.27e-14 |
| Log allocation vs. scalar optimizer | 1,024 | 3.56e-15 |
| Log-allocation KKT residual | 1,024 | 4.45e-16 |
| Legacy central portfolio objective vs. bit masks | 1,024 | 5.33e-15 |
| Legacy downside portfolio objective vs. bit masks | 1,024 | 4.45e-15 |
| Fixed maximin vs. independent epigraph and tangent LP checks | 64 | 3.40e-14 |

All checks met `1e-8 * max(1, abs(reference))` and the returned plans were feasible. Constant-payoff simplex ties, zero-rate and zero-scale activities, cap saturation, mandatory pins, zero time and exclusive groups were included. Ten fixed malformed or infeasible inputs were rejected, including duplicate IDs, impossible pins, malformed shapes, overflow and invalid probabilities. The ten existing tests also passed. [Per-case validation data](results/validation.json)

## Held-out decision quality

Development selected EV from four feasible baselines (moderate mean 0.02027) and shared-factor minimax regret from four contenders (0.02494). The selection was committed before held-out scoring. Held-out samples comprise 500 independently generated families and two latent draws per family in each stratum. No cases were excluded. All 48,000 policy evaluations satisfied the resource constraints.

| Stratum | All flex | Greedy | EV | Adaptive maximin | Fixed maximin | Minimax regret | Shared fixed maximin | Shared minimax regret |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Nominal | .44237 | .00734 | .00000 | .05936 | .05977 | .00739 | .05977 | .00465 |
| Moderate | .43889 | .03097 | .02565 | .07699 | .07955 | .02979 | .07935 | .03081 |
| Preference uncertainty | .43112 | .01243 | .00623 | .05974 | .06177 | .01211 | .06177 | .01091 |
| Probability misspecification | .44345 | .12367 | .11909 | .15407 | .15563 | .12445 | .15561 | .12269 |
| Correlated outcomes | .41809 | .02488 | .01657 | .06204 | .06471 | .02198 | .06412 | .02073 |
| Tight budgets | .36585 | .01977 | .00871 | .05639 | .05911 | .01816 | .05911 | .01341 |
| Equal-weight aggregate | .42330 | .03651 | .02938 | .07810 | .08009 | .03565 | .07996 | .03387 |

Entries are mean normalized regret. Lower is better. Full results include raw mean regret, p95 and family-bootstrap intervals for each stratum and policy. [Held-out summary](results/heldout-summary.json)

| Moderate policy | Mean raw points | Mean normalized with 95% CI | P95 normalized with 95% CI | Runtime median / p95 ms |
| --- | ---: | --- | --- | ---: |
| All flex | 7.3470 | .4389 [.4219, .4558] | .7463 [.7191, .7667] | .001 / .001 |
| Greedy | .4242 | .0310 [.0265, .0357] | .1544 [.1305, .1777] | .335 / .731 |
| EV | .3386 | .0257 [.0223, .0292] | .1399 [.1174, .1601] | .403 / 1.255 |
| Adaptive maximin | 1.0647 | .0770 [.0693, .0853] | .2838 [.2594, .3073] | 2.054 / 5.392 |
| Fixed maximin | 1.1133 | .0796 [.0718, .0875] | .2833 [.2595, .3116] | 5.035 / 16.447 |
| Minimax regret | .3940 | .0298 [.0262, .0335] | .1431 [.1235, .1537] | 5.568 / 15.578 |
| Shared fixed maximin | 1.1109 | .0793 [.0717, .0874] | .2833 [.2595, .3116] | 16.697 / 51.170 |
| Shared minimax regret | .3971 | .0308 [.0268, .0348] | .1563 [.1370, .1669] | 5.894 / 16.178 |

The contender added 0.00515 mean normalized regret in the moderate stratum (95% paired interval 0.00247 to 0.00797), or 0.0585 raw points. Nominal EV regret was zero to numerical precision, so its relative difference is undefined. The contender added 0.00465 normalized regret (95% paired interval 0.00383 to 0.00553) and exceeded the prespecified near-zero nominal allowance.

**Perfect-information upper bound.** In the moderate stratum the upper bound averaged 19.1171 utility points, 4.5549 points above the truth-informed expected-utility reference. The bounds for nominal, preference, misspecified, correlated and tight strata were 19.2431, 19.6083, 18.8082, 18.9973 and 13.7808 points respectively. This oracle sees realized joint outcomes before commitment and is excluded from baseline selection and the release gate.

## Why the robust policies lost

In the moderate generator the conditional mean preference equals the central preference, forecast errors are centered and independent of preferences, and utility is linear in each. For any fixed decision its expected utility over those latent draws therefore equals its central expected utility. EV maximizes this raw expectation. Normalization changes the relative weight of instances, so the empirical normalized comparison was still required.

Shared-factor minimax regret changed EV's decision in 63.0% of moderate families. In post-run analysis, changes involving a different commitment set accounted for 128 of 1,000 draws and averaged 0.03009 added normalized regret on those draws. Flex-only changes accounted for 502 draws and averaged 0.00260 added regret. The shared ambiguity set covered all correlated-stratum truths and none of the moderate truths, whose probability shifts are independently drawn. The independent box covered all moderate truths, yet independent minimax regret also trailed EV (.02979 vs. .02565). In the misspecified stratum neither ambiguity set covered the truth. Exact EV still had the lowest mean normalized regret there. Fixed maximin can solve the allocation timing problem while optimizing a worst-case utility advantage that scores poorly on average latent-truth regret. [Exploratory breakdown](results/exploratory.json)

## Computational cost

On Linux x86-64 with an AMD EPYC 9V74 shared CPU and one BLAS thread, the validation suite took 9.61 seconds, development simulation took 5.65 seconds, and held-out simulation took 129.56 seconds. Per-policy times cover the Python research implementations and omit common preprocessing. The legacy comparison's policy time is for its research implementation under common feasibility constraints. The held-out simulation shared the host with a short run of the audited Node workload. Runtime is descriptive and was not a release gate here.

[Protocol](PROTOCOL.md) · [Reproduction and input schema](README.md) · [Development raw data](results/development-raw.jsonl.gz) · [Held-out raw data](results/heldout-raw.jsonl.gz)
