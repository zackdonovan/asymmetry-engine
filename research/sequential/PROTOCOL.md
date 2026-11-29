# Sequential opportunity evaluation protocol

This study extends [the fixed-allocation acquisition study](../acquisition/README.md)
to rolling decisions with outcome feedback. Expected value had the lowest
mean regret of every robust policy tested in all six fixed-allocation strata.
The fixed-allocation query study achieved a 5.19% reduction in normalized regret
against no-query EV, missed its 10% target, and performed worse under likelihood
misspecification. Those results motivate, and are separate from, this experiment.

## Simulator

An independent episode contains 24 weekly decisions. The latent state consists
of a binary opportunity regime and a binary preference, both initialized by fair
coins and evolving by independent flips. Base hazards are .06 and .04. Each
week presents three distinct visible opportunity archetypes from catalog IDs
0–5 without replacement and one hidden archetype uniformly from IDs 4–7.
Each draw corresponds to a distinct opportunity, even if the hidden archetype
duplicates a visible one. The catalog specifies sectors, two resource costs and
success/failure payoffs. Outcomes are independent given the regime, with
success probability .76 in the matching sector and .25 otherwise. Marginalizing
the shared regime induces dependence among opportunities. Preference multiplies
successful payoffs by 1.25 for its sector and .75 for the other sector.

Each weekly budget is four hours and four cash units, with no borrowing or
carryover. Before committing, eligible policies may buy up to two distinct
actions with observations arriving immediately. Querying the regime consumes
one hour and .15 utility, eliciting a noisy sector preference consumes one
cash and .15 utility, and search consumes one hour, one cash and .25 utility.
Search reveals a previously invisible opportunity's context. It does not
observe an outcome. Agents fund any feasible visible subset or abstain. They
observe only binary outcomes of funded opportunities before the next week.
The simulator draws all potential outcomes and responses in advance, so paired
policies face common tapes even when their decisions differ. Evaluator utility,
true states, actual response parameters and unfunded outcomes are private.

The six equally weighted scenarios are nominal, reversed regime response
(.20 accuracy in place of .85), abrupt channel switch (.85 to .20 after the
first 12 weeks), fast regime change (.32 hazard), fast preference change (.24
hazard), and downside-sensitive utility. Preference response accuracy is .85
throughout. Downside utility subtracts 1.25 times the negative part of gross
portfolio payoff, with the surcharge computed on the joint realized portfolio.
Acquisition fees are then subtracted. Agents know the stated utility function.
They receive no scenario label or latent shift notification.

## Policies

- Static greedy prioritizes positive prior singleton utility per combined
  resource and packs feasible candidates. Static EV enumerates feasible subsets
  at the same prior. Both ignore feedback and acquire no information.
- Bayesian EV uses a filtered belief, the nominal hazards and exact allocation.
  Thompson samples a joint state from that same filter before optimizing.
  Both use only funded outcomes for learning.
- EVSI and two-slot lookahead use the nominal filter. They compare stopping
  against the exact current-deadline expected utility of each eligible query,
  accounting for resource displacement and fees. Lookahead re-evaluates
  after each response. Both assign zero continuation value beyond the deadline.
- Historical EVSI uses pooled channel accuracy and regime hazard estimated
  from 600 separate synthetic episodes with adjudicated regimes, including
  smoothed counts, and uses the same one-slot decision rule. The archive
  contains 100 episodes from each generator and supplies development knowledge
  of the range of conditions, without any held-out tapes or identifiers.
- A Bayesian mixture tracks six configurations, crossing three regime probe
  qualities (.85, .50, .20) with two regime hazards (.06, .32).
  Filter updates condition jointly on the hidden state and configuration.
  Each week a 4% refresh mixes configuration weights toward uniform at fixed
  state, allowing model changes. Uniform-mixture variants use no query,
  one-slot EVSI, or two-slot lookahead.
- Trained-mixture variants initialize weights from archived episodes. Each
  episode votes for its nearest grid configuration based on empirical probe
  accuracy and flip rate. Counts start at one per configuration. The same
  uniform refresh then lets evaluation evidence change the weights.
- Scheduled exploration mandates a regime query in the first three weeks of
  every six-week block. Its fixed-model ablation uses the identical schedule
  with nominal parameters. Directed exploration mandates the query when the
  posterior-weighted positive one-slot net gain under individual configurations
  exceeds .30 points. That optimism is a heuristic for identifying potential
  value in learning which channel applies. It ignores the current opportunity
  cost of foregoing a different query. When exploration does not trigger,
  these variants follow one-slot EVSI.
- The risk-neutral ablation uses the uniform one-slot mixture but optimizes
  unpenalized payoff. It is evaluated under the same scenario objective.

The comparison is a finite partially observed, combinatorial contextual
decision problem with endogenous observations. Current-deadline planning
has exact backups across binary and categorical observations. It leaves
cross-week value of information unoptimized, including the value of learning
from a funded opportunity. Bayesian filtering accounts for conditional feedback
from selected opportunities. Repeated choices are limited by replenishing
budgets. Search has a finite, known archetype prior.

## Scoring and analysis

The oracle knows each week's regime, preference and full menu. It must fund
within the same full budget and chooses before seeing potential binary
outcomes. This free-discovery, latent-state oracle is an upper bound on
achievable conditional utility. Cumulative regret sums the oracle's conditional
expected utility minus the chosen portfolio's conditional expected utility
after acquisition fees. Realized utility separately uses sampled outcomes.
Report realized utility per total hour and per cash using ratios of aggregate
means, resource consumption by acquisition and funding, query counts and revealed
opportunities funded. Report the lower tail of realized utility and upper tail
of regret. Calibration uses all three visible opportunities at the point of
commitment, before outcome observation, with Brier and log loss plus ten
equal-width reliability bins. It is scored even for unfunded items in simulation.
Report second-half scores and wave-level forecasts of channel quality and regime
hazard for diagnosing adaptation. No cases are excluded.

Freeze seed manifest, policies and development selections before running
held-out evaluation. The primary comparison is the development-selected
mixture versus the development-selected baseline, each selected by minimum
equal-stratum mean cumulative regret with ties in implementation order.
Use 4,000 paired bootstrap replicates, resampling complete independent episodes
within scenario and averaging strata equally. Report absolute and relative
regret reduction with a 95% percentile interval. A 10% point reduction
with interval excluding zero is the practical improvement target. Other
comparisons, intervals and subgroup analyses are descriptive. All policies
have the same resource caps, and acquisition variants differ in their maximum
depth or voluntarily spend different amounts. Selection and held-out scoring
are deterministic given the manifest and pinned NumPy.

## Background

- Belief-state planning and finite-horizon backups follow the POMDP framework
  described by Kaelbling, Littman and Cassandra.
  [Planning and acting in partially observable stochastic domains](https://doi.org/10.1016/S0004-3702(98)00023-X)
- Posterior sampling supplies an exploration baseline for decisions with
  uncertain context effects. Here it samples latent states rather than
  learning unrestricted reward functions.
  [A Tutorial on Thompson Sampling](https://arxiv.org/abs/1707.02038)
- Preference comparison, active testing and search enter the same expected
  utility calculation after resourcing each query. The project’s earlier
  protocol describes the relation to expected value of sample information.
  [Fixed-allocation acquisition protocol](../acquisition/PROTOCOL.md)
- Brier score and log loss score probabilities against outcomes, with reliability
  bins reported alongside them.
  [Strictly Proper Scoring Rules, Prediction, and Estimation](https://doi.org/10.1198/016214506000001437)
