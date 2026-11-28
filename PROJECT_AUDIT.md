# Asymmetry Engine project audit

Audited revision `72560fafb8db4dd729d49232858dbbfde679b2be`, the sole commit in the checkout and the remote default branch at inspection. The review covered all eight tracked files, including the data, browser entry points, and tests.

## Objective and architecture

The project helps someone structure a personal decision, compare discrete opportunities to a fallback, and allocate discretionary hours. The static site loads one fictional JSON dataset over HTTP. Browser JavaScript holds and edits the active shortlist, computes rankings and plans synchronously, and writes snapshots and free-text outcome logs to origin-local storage. The HTML sets a same-origin content security policy. The engine has a CommonJS export used by Node tests. The CSS supplies responsive presentation. There are no runtime package dependencies, training jobs, experiment logs, datasets of observed outcomes, or CI workflows in the audited revision.

Capture and discovery are ordered keyword matches and generic templates. The empty-input discovery path selects the bet with the largest feasible scenario payoff against the central fallback. Templates prefill plausible-looking numbers without eliciting or validating them. The README accurately describes templating and fictional data. Treat this layer as input scaffolding. It establishes neither a discovery algorithm nor a forecasting capability.

## Model and validity

| Component | What the code computes | Boundary of the result |
| --- | --- | --- |
| Screening | An additive weighted sum of immediate and future effects, less differential time and money cost, evaluated at central probabilities | Units, trade-offs, time discount, and linear utility are assumed. The four preference profiles are one-sided perturbations of selected weights or costs. They do not define a confidence region. |
| Probability range | Extrema of a linear expectation over a box intersected with the probability simplex. Starting at the lower bounds and filling capacity in payoff order is optimal by an exchange argument. | Action and fallback distributions vary separately. Comparison under shared latent conditions would require restrictions linking their distributions. |
| Break-even | The root of a linear mixture that varies the designated outcome probability and proportionally redistributes the other central probabilities, subject to the input bounds | A null result rules out a crossing on that path or indicates a degenerate case. A crossing can exist elsewhere in the feasible simplex. |
| Binary test | Central expected value of sample information for a fixed fallback and a cost in utility points. Per signal, choose the larger of zero and the joint probability-weighted action advantage. | Assumes known likelihoods, a stable action and fallback, and no delay or budget effects beyond the entered cost. Test-first is absent from the planner. |
| Flexible hours | Maximizes the sum of weighted `scale * log(1 + rate * hours)` under caps and a time budget. Bisection equates interior marginal utilities and clips at bounds. | Valid for finite, nonnegative, separable utilities. The inputs are uncalibrated. Rate governs both initial marginal value and curvature. |
| Portfolio | Enumerates feasible unpinned subsets, respecting time, pins and exclusive groups. Subtracts the flexible-only value and omits standalone time cost to price displaced time once. | Conditional optimality for the implemented additive objective and selected uncertainty profiles. Per-bet cash caps do not constrain total spend. It optimizes worst expected utility over marginal ambiguity, which differs from realized portfolio risk. Correlation alone leaves expected additive utility unchanged at fixed marginals. Common factors matter when they restrict simultaneous marginal shifts or when utility depends on realized portfolio outcomes. |

## Findings in priority order

1. **The displayed plan and the pessimistic objective use different information.** The engine selects whole bets before choosing a preference profile but recomputes the flexible split for every profile during scoring. The UI shows only the central split. This is coherent if the profile becomes observable before flexible hours are assigned. The product has no such decision stage. For the six-hour central winner, evaluate the displayed split against each profile's optimized all-flex fallback to isolate the effect of granting the selected plan adaptive allocation. The benchmark also evaluates the two displayed splits as fixed commitments. These are evaluations of the existing recommendations under explicit fallback conventions. A future fixed-allocation robust solver needs an explicit fallback convention.
2. **The optimization contract is incomplete.** Cash is a penalty with a per-bet cap, so individually admissible bets can collectively overspend a user's weekly budget. Related activities can double count payoffs and complementarities cannot be represented. The UI turns an existing bet's template drafts into an exclusive group by default, though the variants may be complementary. Hard constraints are manual attestations. Imported entries can arrive already marked as passing, and changing the fallback name leaves its review intact.
3. **Boundary validation can silently alter the search.** Direct probes on the demo exposed a missing pin silently ignored, duplicate IDs cutting feasible combinations from eight to six, an unknown flexible domain yielding a NaN score, and a finite weight of `Number.MAX_VALUE` yielding an infinite screening score. The UI generates IDs on import, which reduces one path to duplicate IDs. Stored snapshots and direct engine calls still need validation. The score validator short-circuits decision and test validation for blocked entries. Numeric input fields allow quantities whose products overflow. The editor rounds probability percentages to six decimals, while scoring checks the probability sum to a tighter tolerance, so editing an imported one-third distribution can reject unchanged inputs. The blank-list refresh calls scoring outside its error handler.
4. **Core product workflows are partial.** The fallback can be renamed in the browser, but editing its outcomes or costs requires JSON import. Nonzero fallback models can be screened, then are rejected by the planner. The editor exposes neither scenario add/remove nor explicit exclusive-group editing. The qualitative outcome log is mutable and has no resolved scenario, observation horizon, or contemporaneous forecast snapshot. Snapshot storage has no export, deletion, schema migration, or cross-tab conflict handling. Startup depends on loading and scoring the demo before attaching controls, so a fixture load failure also disables the blank shortlist workflow.
5. **Latency is exposed to input shape.** Scoring and planning run on the main thread after edits. At 16 candidates, enumeration visits up to 65,536 leaves. The per-profile allocation cache keys on numeric residual hours. Equal durations reuse allocations heavily, while distinct subset sums can cause a bisection and cache entry per leaf and profile. Neither a single test timing nor subset count measures interactive latency.
6. **Evidence is demo-grade.** Example outcomes and odds are authored. The original tests check important invariants, but the fixture test only asserted finite scores and the dashboard test substitutes a VM DOM and fetch. The allocator test checks one interior case and saturation. There are no independent oracles across estimands, no grouped or temporal holdouts, no baseline policy comparisons and no user evaluation. There is no fitted model or split in which to diagnose train/test leakage. Reusing the authored demo to select policies and then claiming generalization would be circular. Outcome logs cannot identify utility of unchosen actions.

## Reproduction and performance

Run from the repository root with Node 24.22.3 and Python 3 for the local browser flow.

```sh
node --test tests/*.test.cjs
node scripts/baseline.cjs
python3 -m http.server 8000 --bind 127.0.0.1 --directory site
```

The nine original tests passed. The benchmark prints fixture SHA-256, screening outputs, ranked plan summaries, and runtime on two deterministic synthetic workloads. It snapshots the browser's current four activity defaults and uses stable fixture indices as IDs. The binary test parameters now live in the same demo fixture consumed by the browser and CLI. The timer covers scoring plus planning, with one warm-up and five serial samples by default. Both stress cases use the same 16 cloned, renamed scenario models, budget, and four activities. The repeated case uses 1-hour actions and the distinct case uses dyadic durations yielding a unique sum per subset. This is a cache sensitivity experiment on an engine workload. It does not measure browser responsiveness, memory, or decision quality.

| Fictional bet | Central screening EV | Range across tested profiles |
| --- | ---: | --- |
| Repair cafe checklist | 1.075 | [0.4625, 2.0625] |
| Seed library shift | 0.745 | [-0.225, 2.18875] |
| Watering tool | -0.100 | [-1.575, 1.6875] |

For the watering-tool example, the proportional break-even probability is 0.170731707. The positive signal occurs with probability 0.253 and triggers commitment. The negative signal triggers fallback. Gross information value is 0.434 points and net value after cost is 0.254 points. At six hours, both planner objectives evaluate eight feasible portfolios. Central chooses the half-hour repair cafe bet, with a central score of 0.578137953 and reported worst score of -0.037435134. Downside chooses all flexible time and reports zero. The separate 16-bet test verifies the candidate bound and 65,536 subsets. The repository reports no additional measured outcomes or external experimental claims to reproduce.

A headless Chromium 156.0.8078.79 smoke run confirmed both six-hour UI recommendations and captured no page errors during that flow. When rescored against the same profile-optimized fallback that the engine uses, the central winner's displayed split has a worst score of **-0.141651511**, 0.104216377 points below the reported score. Against the displayed fixed all-flex split it scores -0.037435134 in this example. The gap depends on the fallback convention.

| Synthetic workload | Feasible plans | Min / median / max, ms |
| --- | ---: | --- |
| Equal durations | 65,536 | 262.8 / 282.0 / 309.1 |
| Distinct dyadic durations | 65,536 | 3,713.7 / 3,953.0 / 4,556.5 |

Measured on Linux x64, Node v24.22.3, AMD EPYC 9V74. The two workloads ran in sequence on a shared host. Compare runtimes using repeated measurements on the same target machine. The recorded fixture SHA-256 is `a359403224158ceb6d9ea16b42609babb845e0046c4cc330d993c452229260dd`.
