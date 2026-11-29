# Fixed weekly allocation and synthetic decision quality

This study implements ranks 1 and 2 of the audited roadmap on top of commit `5cc461dcfcc27e82a15b891c8e3811679b683981`. The research CLI commits a single feasible set of bets and a single flexible-hours vector. The browser engine and its UI are preserved as the audited reference. The [protocol](PROTOCOL.md) defines which information each policy may use.

## Model and algorithms

For a decision `(S, x)` with committed bets `S` and flexible hours `x`, model utility under preference weights `w` and success probabilities `p` as

```text
U(S, x; w, p) = sum_{i in S} [w · (a_i + p_i (b_i - a_i)) - price * dollars_i]
                + sum_j w_j scale_j log(1 + rate_j x_j)
```

Here `a_i` and `b_i` are the two latent outcome effect vectors. Require every pin, at most one commitment per exclusive group, total committed cash within the weekly cash cap, and committed hours plus flexible hours within the weekly time budget. Each flexible allocation lies between zero and its activity cap. Time reduces the residual flexible budget and cash consumes a hard cap and incurs a utility cost. The cash price is common to all policies.

- **Expected value** maximizes central expected utility over feasible subsets and their central-optimal flexible splits.
- **Cost-aware greedy** adds the feasible bet with the greatest positive incremental central utility per sum of time and cash budget fractions. It reoptimizes flexible hours for each proposed move and stops at a local optimum.
- **All flex** assigns flexible hours after mandatory pins and supplies the common fixed fallback used by the fixed maximin policies.
- **Existing profile-adaptive maximin** chooses commitments by maximizing the worst profile-specific score after both the chosen plan and its fallback have been reallocated under that profile. The benchmark applies those scoring semantics under a common hard cash limit and executes the central flexible split. The legacy Node engine is run directly in the solver checks.
- **Fixed maximin** maximizes the worst utility advantage over the fixed fallback. A comparison shares the same preference row and probabilities between the plan and fallback. Effects of any mandatory bets in both cancel.
- **Minimax regret** minimizes the largest difference between the profile-and-probability-specific optimum and the utility of the single fixed decision. Both robust objectives run with independent intervals and with a shared latent probability shift.

The fixed solver enumerates feasible subsets and represents all useful flex splits by the hours of the first activity. Each utility row is a concave sum of two log terms. The maximum of the lower envelope lies at an endpoint, stationary point of an active row, or intersection of rows. Differentiating a row or a pairwise difference and multiplying by the positive denominators gives a linear numerator. This identifies stationary points directly and partitions the crossing search into monotone intervals. The finite ambiguity vertices for minimax regret suffice because, conditional on preferences, the regret of a fixed plan is the maximum of affine differences in the probabilities. This convex function achieves a maximum at a vertex of the box or segment. For each profile and subset, all probability vertices share the same flexible utility curve, so the worst offset can be taken before optimizing the envelope.

For held-out regret, the evaluator reoptimizes using the latent preference and true marginal probabilities. The separate **perfect-information upper bound** also sees realized joint outcomes before allocating, and is integrated over their exact joint probabilities. Both references satisfy the same time and cash caps. With additive outcome utility, common shocks preserving the marginals leave every fixed decision's expected utility unchanged. They can change the value of perfect information. The correlated stratum combines a common shift of the marginal forecasts and conditional dependence from a common binary outcome shock.

## Reproduce

From the repository root, use Python 3.12.14, NumPy 2.3.5, SciPy 1.17.0 and Node v24.22.3. Run serially for comparable timings.

```sh
python -m pip install -r research/requirements.txt
export OPENBLAS_NUM_THREADS=1
node --test tests/*.test.cjs
python research/validate.py
python research/benchmark.py development
python research/summarize.py development
python research/benchmark.py heldout
python research/summarize.py heldout
python research/diagnose.py
```

To make a fixed decision for one versioned snapshot, pipe its JSON object to `python research/decide.py --policy fixed`. The `case` object in each raw result row is a complete example. `ids`, `groups`, `pins` contain strings. `hours`, `dollars`, `p` and `radius` index candidates. `scales`, `rates` and `caps` index the two flexible activities. `outcomes` is candidate × failure/success × effect domain, and `weights` is five preference rows × effect domain, central first. `time` and `cash` are weekly limits and `price` is the marginal cash penalty in utility points per dollar. The CLI reports committed IDs, resource totals and the two fixed hours. Its maximin score is in points above the fixed fallback at the least favorable modeled state.

Raw compressed JSON Lines include observed cases, seed spawn keys, latent truth, policy decisions, regret and times. Each line is a base family, with both truth draws stored together. `protocol.json` specifies base seeds and the bootstrap manifest. Timing values vary across runs. The measured per-policy times exclude construction of inputs, shared feasible-subset enumeration and belief rows, and evaluator work. End-to-end runtime files include case generation, oracle scoring and raw output. `validation.json` retains per-case objective errors and rejected edge cases.

## Scope and limitations

The research CLI supports one to six candidates and two flexible activities. All reported synthetic comparisons use equal decision-time information and one-shot commitments. The legacy planner has up to 16 candidates and a different numerical allocator. The study checks small-case legacy correctness for the stated objective with cash deliberately slack, and checks the cash-constrained research solver against independent feasible masks and a tangent LP certificate. It does not establish interactive latency, human decision quality, forecast calibration, or benefits of paid information acquisition. The uncertainty shapes, cash prices and user preferences are synthetic and are known to the experiment author. The held-out generator changes candidate-count configuration and draws independent families, while retaining the same class of utility and resource models.
