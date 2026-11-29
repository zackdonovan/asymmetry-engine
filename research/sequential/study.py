"""Sequential opportunity benchmark with finite Bayesian beliefs."""
import argparse
from functools import lru_cache
import gzip
import itertools
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
STATES = np.array(list(itertools.product(range(2), repeat=2)))
# Each row is a context: sector, hours, cash, success payoff, failure payoff.
CATALOG = np.array([
    [0, 2, 2, 6, -3], [1, 2, 2, 6, -3], [0, 3, 1, 8, -4],
    [1, 3, 1, 8, -4], [0, 1, 2, 4, -2], [1, 1, 2, 4, -2],
    [0, 2, 1, 7, -3], [1, 2, 1, 7, -3],
])
CHANNELS = (.85, .50, .20)
HAZARDS = (.06, .32)
CAPS = (4, 4)
COSTS = ((1, 0, .15), (0, 1, .15), (1, 1, .25))
POLICIES = {
    "greedy": ("static", "greedy"),
    "static_ev": ("static", "none"),
    "thompson": ("fixed", "sample"),
    "bayes_ev": ("fixed", "none"),
    "evsi": ("fixed", "one"),
    "lookahead": ("fixed", "two"),
    "bank_ev": ("bank", "none"),
    "bank_evsi": ("bank", "one"),
    "bank_lookahead": ("bank", "two"),
    "historical_evsi": ("historical", "one"),
    "sentinel": ("bank", "sentinel"),
    "directed": ("bank", "directed"),
    "trained_bank_evsi": ("trained_bank", "one"),
    "trained_bank_directed": ("trained_bank", "directed"),
    "probe_blind": ("fixed", "sentinel"),
    "risk_neutral": ("bank", "one"),
}
SCENARIOS = ("nominal", "reversed", "switch", "fast", "preference", "downside")
WAVES = 24


def probabilities(ids):
    sectors = CATALOG[list(ids), 0]
    return np.where(STATES[:, 0, None] == sectors, .76, .25)


def payoff(ids, outcomes, preference, risk):
    rows = CATALOG[list(ids)]
    matches = rows[:, 0] == np.asarray(preference)[..., None]
    gross = np.sum(np.where(outcomes, rows[:, 3] * np.where(matches, 1.25, .75),
                            rows[:, 4]), axis=-1)
    return gross - risk * np.maximum(0, -gross)


@lru_cache(maxsize=16384)
def portfolios(menu, hours, cash, risk):
    plans, values, spend = [()], [np.zeros(4)], [(0, 0)]
    for count in range(1, len(menu) + 1):
        for indices in itertools.combinations(range(len(menu)), count):
            ids = tuple(menu[i] for i in indices)
            h, c = CATALOG[list(ids), 1:3].sum(axis=0)
            if h > hours or c > cash:
                continue
            p = probabilities(ids)
            outcomes = np.array(list(itertools.product(range(2), repeat=count)))
            mass = np.prod(np.where(outcomes[:, None], p, 1-p), axis=2)
            rewards = payoff(ids, outcomes[:, None], STATES[:, 1], risk)
            plans.append(indices)
            values.append(np.sum(mass * rewards, axis=0))
            spend.append((int(h), int(c)))
    return plans, np.array(values), spend


def update(belief, likelihood):
    weighted = belief * likelihood
    mass = weighted.sum()
    return mass, weighted / mass


def transition(belief, hazards, preference_hazard=.04):
    view = belief.reshape(-1, 2, 2)
    h = hazards[:, None, None]
    view = (1-h)*view + h*view[:, ::-1]
    return ((1-preference_hazard)*view + preference_hazard*view[:, :, ::-1]).reshape(-1, 4)


def initial(mode, historical):
    if mode in ("bank", "trained_bank"):
        configs = np.array(list(itertools.product(CHANNELS, HAZARDS)))
        weights = historical["weights"] if mode == "trained_bank" else np.full(len(configs), 1/len(configs))
        return np.repeat(np.asarray(weights)[:, None] / 4, 4, axis=1), configs
    config = historical["pooled"] if mode == "historical" else (.85, .06)
    return np.full((1, 4), .25), np.array([config])


def likelihood(configs, query, answer):
    target = STATES[:, query]
    accuracy = configs[:, 0, None] if query == 0 else .85
    return np.where(target == answer, accuracy, 1-accuracy)


def choose(belief, configs, menu, hidden_prior, hours, cash, available, depth, risk):
    """Exact finite-tree search at the current deadline, with optional stopping."""
    _, values, _ = portfolios(menu, hours, cash, risk)
    best = float((values @ belief.sum(axis=0)).max())
    action = None
    if depth == 0:
        return best, action
    for q in available:
        h, c, fee = COSTS[q]
        if h > hours or c > cash:
            continue
        remaining = tuple(i for i in available if i != q)
        if q == 2:
            branches = [(1 / len(hidden_prior), belief, menu + (candidate,))
                        for candidate in hidden_prior]
        else:
            branches = [(*update(belief, likelihood(configs, q, answer)), menu)
                        for answer in (0, 1)]
        score = sum(mass * choose(post, configs, choices, hidden_prior,
                                 hours-h, cash-c, remaining, depth-1, risk)[0]
                    for mass, post, choices in branches) - fee
        if score > best + 1e-10:
            best, action = score, q
    return best, action


def directed_probe(belief, configs, menu, risk):
    """Probe when knowledge of the channel would materially change its value."""
    base = portfolios(menu, *CAPS, risk)[1]
    h, c, fee = COSTS[0]
    after = portfolios(menu, CAPS[0]-h, CAPS[1]-c, risk)[1]
    optimistic = sum((np.where(STATES[:, 0] == answer,
                               configs[:, 0, None], 1-configs[:, 0, None]) * belief
                      @ after.T).max(axis=1) for answer in (0, 1))
    gain = optimistic - (belief @ base.T).max(axis=1) - fee*belief.sum(axis=1)
    return np.maximum(gain, 0).sum() > .30 and configs.shape[0] > 1


def historical_fit(seed, episodes):
    """Estimate a pooled channel and hazard from separate adjudicated logs."""
    rng = np.random.default_rng(seed)
    correct = flips = 0
    comparisons = episodes * (WAVES - 1)
    assignments = np.ones((len(CHANNELS), len(HAZARDS)))
    for episode in range(episodes):
        tape = generate(rng, SCENARIOS[episode % len(SCENARIOS)])
        matches = sum(w[0] == w[5] for w in tape)
        changes = sum(a[0] != b[0] for a, b in zip(tape, tape[1:]))
        correct += matches
        flips += changes
        channel = int(np.argmin(np.abs(np.array(CHANNELS) - matches/WAVES)))
        hazard = int(np.argmin(np.abs(np.array(HAZARDS) - changes/(WAVES-1))))
        assignments[channel, hazard] += 1
    return {"pooled": ((correct + 1) / (episodes * WAVES + 2),
                       (flips + 1) / (comparisons + 2)),
            "weights": (assignments.ravel()/assignments.sum()).tolist()}


def generate(rng, scenario):
    regime, preference = rng.integers(2, size=2)
    tape = []
    for wave in range(WAVES):
        if wave:
            regime ^= int(rng.random() < (.32 if scenario == "fast" else .06))
            preference ^= int(rng.random() < (.24 if scenario == "preference" else .04))
        visible = tuple(int(i) for i in rng.choice(6, 3, replace=False))
        hidden = int(rng.choice((4, 5, 6, 7)))
        p = np.where(CATALOG[list(visible + (hidden,)), 0] == regime, .76, .25)
        outcomes = rng.random(len(p)) < p
        accuracy = .20 if scenario == "reversed" or (scenario == "switch" and wave >= WAVES//2) else .85
        probe = int(regime if rng.random() < accuracy else 1-regime)
        answer = int(preference if rng.random() < .85 else 1-preference)
        tape.append((regime, preference, visible, hidden, outcomes, probe, answer))
    return tape


def evaluate(tape, scenario, policy, historical, seed):
    mode, rule = POLICIES[policy]
    belief, configs = initial(mode, historical)
    rng = np.random.default_rng(seed)
    risk = 1.25 if scenario == "downside" else 0.
    objective_risk = 0. if policy == "risk_neutral" else risk
    totals = dict.fromkeys(("utility", "regret", "late_regret", "fees", "probe",
                            "preference", "discovery", "hours", "cash", "funded",
                            "discovered_funded", "deploy_hours", "deploy_cash",
                            "bad_waves", "brier", "log_loss", "late_brier"), 0.)
    bins = np.zeros((10, 3))
    wave_metrics = []
    for wave, (regime, preference, visible, hidden, outcomes, probe, answer) in enumerate(tape):
        if wave and mode != "static":
            belief = transition(belief, configs[:, 1])
            if mode in ("bank", "trained_bank"):
                # Allow the quality/speed hypothesis to change without losing state information.
                belief = .96 * belief + .04 * belief.sum(axis=0) / len(configs)
        menu = visible
        hours, cash = CAPS
        fees = 0.
        available = (0, 1, 2)
        depth = {"one": 1, "two": 2, "sentinel": 1, "directed": 1}.get(rule, 0)
        explore = ((rule == "sentinel" and wave % 6 in (0, 1, 2)) or
                   (rule == "directed" and directed_probe(belief, configs, menu,
                                                         objective_risk)))
        for slot in range(depth):
            _, q = choose(belief, configs, menu, (4, 5, 6, 7), hours, cash,
                          available, depth-slot, objective_risk)
            if explore:
                q = 0
            if q is None:
                break
            h, c, fee = COSTS[q]
            hours -= h
            cash -= c
            fees += fee
            available = tuple(i for i in available if i != q)
            totals[("probe", "preference", "discovery")[q]] += 1
            if q == 2:
                menu += (hidden,)
            else:
                _, belief = update(belief, likelihood(configs, q, (probe, answer)[q]))
        state_belief = belief.sum(axis=0)
        plans, values, spend = portfolios(menu, hours, cash, objective_risk)
        if rule == "greedy":
            scores = values @ state_belief
            singles = sorted((i for i, plan in enumerate(plans) if len(plan) == 1),
                             key=lambda i: -scores[i] / sum(spend[i]))
            selected = ()
            for index in singles:
                candidate = tuple(sorted(selected + plans[index]))
                if scores[index] > 0 and candidate in plans:
                    selected = candidate
            index = plans.index(selected)
        else:
            weights = np.eye(4)[rng.choice(4, p=state_belief)] if rule == "sample" else state_belief
            index = int(np.argmax(values @ weights))
        plan = list(plans[index])
        used_h, used_c = spend[index]
        assert 0 <= used_h <= hours and 0 <= used_c <= cash
        ids = tuple(menu[i] for i in plan)
        actual = float(payoff(ids, outcomes[plan], preference, risk)) if ids else 0.
        true_state = 2*regime + preference
        true_values = portfolios(menu, hours, cash, risk)[1]
        oracle = portfolios(visible + (hidden,), *CAPS, risk)[1][:, true_state].max()
        regret = float(oracle - true_values[index, true_state] + fees)
        assert regret >= -1e-10
        forecast = state_belief @ probabilities(visible)
        error = float(np.mean((forecast-outcomes[:3])**2))
        wave_metrics.append([regret, error, float(belief.sum(axis=1) @ configs[:, 0]),
                             float(belief.sum(axis=1) @ configs[:, 1]),
                             int(0 not in available)])
        for probability, outcome in zip(forecast, outcomes[:3]):
            bins[min(9, int(10*probability))] += (1, probability, outcome)
        totals["utility"] += actual - fees
        totals["regret"] += regret
        totals["fees"] += fees
        totals["hours"] += CAPS[0] - hours + used_h
        totals["cash"] += CAPS[1] - cash + used_c
        totals["deploy_hours"] += used_h
        totals["deploy_cash"] += used_c
        totals["funded"] += len(plan)
        totals["discovered_funded"] += int(3 in plan)
        totals["bad_waves"] += int(actual-fees < 0)
        totals["brier"] += error / WAVES
        totals["log_loss"] -= float(np.mean(np.log(np.where(outcomes[:3], forecast, 1-forecast)))) / WAVES
        if wave >= WAVES//2:
            totals["late_regret"] += regret
            totals["late_brier"] += error / (WAVES//2)
        if ids and mode != "static":
            p = probabilities(ids)
            outcome_likelihood = np.where(outcomes[plan], p, 1-p).prod(axis=1)
            # Chosen outcomes are visible. Realized preference-weighted utility is evaluator-only.
            _, belief = update(belief, outcome_likelihood)
    totals["calibration_bins"] = bins.tolist()
    totals["waves"] = wave_metrics
    return totals


def run(split, manifest):
    config = manifest[split]
    historical = historical_fit(**manifest["history"])
    with gzip.GzipFile(HERE / f"{split}.jsonl.gz", "wb", mtime=0) as output:
        for s, scenario in enumerate(SCENARIOS):
            for episode in range(config["episodes_per_scenario"]):
                seed = [config["seed"], s, episode]
                tape = generate(np.random.default_rng(seed), scenario)
                row = {"scenario": scenario, "episode": episode, "seed": seed,
                       "policies": {name: evaluate(tape, scenario, name, historical, seed+[1])
                                    for name in POLICIES}}
                output.write((json.dumps(row, separators=(",", ":")) + "\n").encode())
            print(split, scenario, config["episodes_per_scenario"], flush=True)
    print("Historical fit", historical)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=("development", "heldout"))
    args = parser.parse_args()
    run(args.split, json.loads((HERE / "manifest.json").read_text()))
