# Frozen information acquisition protocol

This extends the fixed-allocation benchmark on PR #2. Expected value beat every
tested robust policy in all six held-out strata. Here the question is whether
paying for specific information before a fixed allocation improves on EV and
simple query rules under the same resource limits.

## Timeline and beliefs

All policies start with the same fixed-allocation case, two preference questions
and one binary test per bet. Pins are already mandatory. At each of one or two
query opportunities a policy may stop or buy one unused feasible query. A query
is feasible only if its cumulative bill leaves a plan that includes all pins.
Every policy commits at the same deadline to a subset and a single flexible-hours
split, with the unused portion of the original weekly time and cash limits.
Waiting carries no extra cost in this model. Queries can displace flexible work
or exclude portfolios. Cash also incurs the existing utility price. Realized
outcomes are unavailable during allocation.

The finite prior gives equal weight to the five inherited preference profiles
and independently to all ±0.15 probability shifts per bet. The correlated
stratum instead uses a single shared sign. Preference questions ask whether the
first domain's weight share exceeds .47 or .53. Bet tests ask whether the latent
success probability exceeds the published central forecast. These are synthetic
proxies for elicitation and experiments. Each response is Bernoulli, independent
of other responses given truth, with correct-sign probability .90 and fair-coin
ties. Noisy uses .62. Misspecified assumes .90 and generates .43, representing
a directionally unreliable signal with an overconfident inference model.
Uninformative uses .50 for both. All policies see the assumed channel, the joint
prior, query costs and their own observed responses. They never see the actual
channel when it departs from the assumed one.

Standard preference queries cost .125 hours each. Bet tests cost .25 hours and
one cash unit each. Cheap divides both costs by eight. Mixed cost draws time
from {.03125, .25, 1, 2} hours and cash from {0, .25, 2, 5} units independently.
Unaffordable sets every query's time cost above the total weekly time budget
and uses the tight allocation limits. About one fifth of families are offered a
random feasible pin. All other generation starts from the fixed benchmark's
candidate and flex distributions. Resource constraints apply on every path.

## Policies

- EV buys no query and maximizes prior expected utility.
- Random preference queries in a uniformly random order of the two preference
  questions, among those currently affordable.
- Raw uncertainty queries the affordable target with the largest posterior
  variance of the preference share or bet probability in their native units.
  Ties use menu order. The two preference questions target the same share.
  These two heuristics spend whenever they have an eligible query.
- EVSI buys the query with the largest positive net posterior expected-utility
  improvement against stopping. It re-runs the one-step rule in the second slot.
- Expected regret reduction uses expected **normalized** regret, including
  cost, for both terminal allocation and one-step query choice. Expected raw
  regret reduction is algebraically identical to EVSI given the same full-budget
  oracle. Normalization creates a genuinely different objective by weighting
  states inversely by the feasible utility span. It uses the assumed support and
  public case data to compute that span before observing any response.
- Lookahead uses exact backward induction over two slots, with optional stopping
  and the EVSI raw utility objective. Its one-slot result must coincide with EVSI.
  Conditional independence permits caching by sorted query-response history.
  The study stops at two slots given the growth in response histories.

Optimization enumerates feasible portfolios and solves the two-variable log
allocation in closed form. The evaluation oracle independently enumerates bit
masks and bisects marginal prices, revealing latent preferences and probabilities
but using the same allocation deadline and original feasible resource limits. It
has no value for further querying because it already knows the latent state and
can decline acquisition. It sees no realized outcome. A separate scalar
optimizer and exhaustive acquisition search validate objectives on small cases.

## Splits and analysis

The manifest freezes independent seeds, candidate-count ranges and family
counts. Each family integrates exactly over its finite latent support and all
reachable response paths. Random preference has one independent order per
family, paired across horizons. The family is the bootstrap unit. The primary
endpoint is equal-stratum mean cost-adjusted normalized regret at one slot.
The strongest comparator among EV, random preference and raw uncertainty, and
the contender among EVSI, expected regret reduction and lookahead, are selected
on development separately for each horizon, breaking ties in listed order.
Also select and report the strongest query-using comparator among the two
heuristics. Freeze selections before held-out execution. Two-slot and per-stratum
comparisons are secondary and their intervals are descriptive.

Regret is oracle utility minus evaluated utility net of costs, in points and
divided by the truth-specific span from the full-budget optimum to the worst
feasible portfolio with zero flex, floored at 1e-8. Spend is counted once
through the feasible resource set and the cash penalty. The target is a point
reduction of at least 10% versus the selected strongest baseline with a paired
95% interval excluding zero improvement. Also report the interval relative to
the 10% threshold. Bootstrap independently within each stratum with common
family resamples for all policies, then average strata equally. No adjustments
for secondary comparisons. Report absolute differences and leave unstable
relative effects undefined for near-zero denominators.

Also compare normalized regret reduction with a prior-only normalized optimizer
to isolate acquisition from changing the allocation objective.

Report the maximum reachable regret over truth and response paths, plus family
worst-case summaries. Report changes in commitment or flex against no-query EV
and against a prior-only plan with the same realized expenditure and objective
(the latter controls for resource displacement on each path). Report queries,
spending, net points saved over EV per query/hour, policy decision time and
terminal solves. Policy timing excludes shared case preparation, span oracle
and evaluation. No cases may be excluded. Machine-dependent timings are
descriptive. Synthetic results apply to the generators in the manifest.
