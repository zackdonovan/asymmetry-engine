"""Exact finite-belief acquisition benchmark on the fixed allocation model."""
import argparse
from dataclasses import dataclass, replace
from functools import cache
from itertools import product
import gzip
import json
from pathlib import Path
import platform
import sys
from time import perf_counter_ns

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from benchmark import encode, generate  # noqa: E402

MANIFEST = json.loads((ROOT / "manifest.json").read_text())
POLICIES = ("ev", "random_preference", "raw_uncertainty", "evsi", "regret_reduction", "lookahead")
BASELINES = POLICIES[:3]


@dataclass(frozen=True)
class Menu:
    case: object
    prior: np.ndarray
    weights: np.ndarray
    probabilities: np.ndarray
    targets: np.ndarray
    assumed: np.ndarray
    actual: np.ndarray
    hours: np.ndarray
    cash: np.ndarray
    random_order: np.ndarray


def family(rng, shape, stratum):
    case = generate(rng, shape, "tight" if stratum == "unaffordable" else "moderate")
    n = len(case.ids)
    if rng.random() < .2:
        candidates = [i for i in range(n) if case.feasible((i,))]
        if candidates:
            case = replace(case, pins=(case.ids[rng.choice(candidates)],)).checked()
    signs = (np.array([[-1] * n, [1] * n]) if stratum == "correlated"
             else np.array(list(product((-1, 1), repeat=n))))
    probabilities = np.tile(case.p + .15 * signs, (len(case.weights), 1))
    weights = np.repeat(case.weights, len(signs), axis=0)
    prior = np.full(len(weights), 1 / len(weights))
    share = weights[:, 0] / weights.sum(axis=1)
    targets = np.column_stack((share, share, probabilities))
    truth = np.column_stack((np.sign(share - .47), np.sign(share - .53),
                             np.tile(signs, (len(case.weights), 1))))
    assumed_accuracy, actual_accuracy = {
        "noisy": (.62, .62), "misspecified": (.90, .43),
        "uninformative": (.50, .50)
    }.get(stratum, (.90, .90))
    hours = np.r_[[.125, .125], np.full(n, .25)]
    cash = np.r_[[0, 0], np.ones(n)]
    if stratum == "cheap":
        hours /= 8
        cash /= 8
    if stratum == "mixed_cost":
        hours = rng.choice([.03125, .25, 1., 2.], n + 2)
        cash = rng.choice([0., .25, 2., 5.], n + 2)
    if stratum == "unaffordable":
        hours[:] = case.time + .25
    return Menu(case, prior, weights, probabilities, targets,
                .5 + (assumed_accuracy - .5) * truth,
                .5 + (actual_accuracy - .5) * truth,
                hours, cash, rng.permutation(2))


def bet_rows(menu):
    bad, good = np.moveaxis(menu.case.outcomes, 1, 0)
    return (menu.weights @ bad.T + menu.probabilities * (menu.weights @ (good - bad).T)
            - menu.case.price * menu.case.dollars)


class Planner:
    def __init__(self, menu):
        self.menu = menu
        self.case = menu.case
        self.subsets = self.case.subsets()
        self.mask = np.array([[i in s for i in range(len(self.case.ids))] for s in self.subsets])
        self.commit_hours = self.mask @ self.case.hours
        self.commit_cash = self.mask @ self.case.dollars
        self.bets = bet_rows(menu)
        self.tie_rank = np.empty(len(self.subsets), dtype=int)
        self.tie_rank[sorted(range(len(self.subsets)), key=lambda i: (
            self.commit_hours[i], tuple(sorted(self.case.ids[j] for j in self.subsets[i]))
        ))] = np.arange(len(self.subsets))
        # Per-family caches. Drop all cached histories together after evaluation.
        self.belief = cache(self.belief)
        self.resources = cache(self.resources)
        self.terminal = cache(self.terminal)
        self.search = cache(self.search)
        self.solves = 0

    def resources(self, queries):
        hours = self.menu.hours[list(queries)].sum()
        cash = self.menu.cash[list(queries)].sum()
        feasible = ((self.commit_hours + hours <= self.case.time + 1e-10)
                    & (self.commit_cash + cash <= self.case.cash + 1e-10))
        return hours, cash, feasible

    def belief(self, history):
        mass = self.menu.prior.copy()
        for query, signal in history:
            positive = self.menu.assumed[:, query]
            mass *= positive if signal else 1 - positive
        return mass / mass.sum()

    def terminal(self, history, normalized, observed=True):
        self.solves += 1
        belief = self.belief(history) if observed else self.menu.prior
        if normalized:
            belief = belief / self.span
        cash_price = self.case.price * belief.sum()
        weights = belief @ self.menu.weights
        hours, cash, feasible = self.resources(tuple(q for q, _ in history))
        ids = np.flatnonzero(feasible)
        scales, rates = self.case.scales, self.case.rates
        caps = np.where(weights * scales * rates > 0, self.case.caps, 0)
        total = np.minimum(np.maximum(0, self.case.time - hours - self.commit_hours[ids]), caps.sum())
        a, b = weights * scales * rates
        r, s = rates
        slope = a * s + b * r
        stationary = ((a * (1 + s * total) - b) / slope if slope else np.zeros_like(total))
        first = np.clip(stationary, np.maximum(0, total - caps[1]), np.minimum(total, caps[0]))
        flex = np.stack((first, total - first), axis=1)
        scores = ((self.mask[ids] @ (belief @ self.bets))
                  + (scales * np.log1p(rates * flex)) @ weights - cash_price * cash)
        tied = np.flatnonzero(scores >= scores.max() - 1e-10)
        best = tied[self.tie_rank[ids[tied]].argmin()]
        return float(scores[best]), (int(ids[best]), flex[best])

    def available(self, history):
        used = {q for q, _ in history}
        return [q for q in range(len(self.menu.hours)) if q not in used
                and self.resources(tuple(sorted(used | {q})))[2].any()]

    @staticmethod
    def extend(history, q, signal):
        return tuple(sorted((*history, (q, signal))))

    def search(self, history, horizon, policy):
        normalized = policy == "regret_reduction"
        stop, _ = self.terminal(history, normalized)
        if not horizon or policy == "ev":
            return stop, None
        eligible = self.available(history)
        if not eligible:
            return stop, None
        belief = self.belief(history)
        if policy == "random_preference":
            return stop, next((int(q) for q in self.menu.random_order if q in eligible), None)
        if policy == "raw_uncertainty":
            targets = self.menu.targets[:, eligible]
            variance = belief @ (targets - belief @ targets) ** 2
            return stop, eligible[int(variance.argmax())]

        best, choice = stop, None
        for q in eligible:
            positive = belief @ self.menu.assumed[:, q]
            children = [self.extend(history, q, signal) for signal in (0, 1)]
            if policy == "lookahead":
                values = [self.search(child, horizon - 1, policy)[0] for child in children]
            else:
                values = [self.terminal(child, normalized)[0] for child in children]
            score = (1 - positive) * values[0] + positive * values[1]
            if score > best + 1e-10:
                best, choice = score, q
        return best, choice

    def tree(self, history, horizon, policy):
        _, query = self.search(history, horizon, policy)
        if query is None:
            return self.terminal(history, policy == "regret_reduction")[1]
        return query, tuple(self.tree(self.extend(history, query, signal), horizon - 1, policy)
                            for signal in (0, 1))

    def clear(self):
        for method in (self.belief, self.resources, self.terminal, self.search):
            method.cache_clear()
        self.solves = 0


def oracle(menu):
    """Independent bit masks and per-activity marginal-price bisection."""
    c = menu.case
    masks = np.array(list(product((False, True), repeat=len(c.ids))))
    keep = ((masks @ c.hours <= c.time + 1e-10) & (masks @ c.dollars <= c.cash + 1e-10))
    for pin in c.pins:
        keep &= masks[:, c.ids.index(pin)]
    for group in set(c.groups):
        keep &= masks[:, [g == group for g in c.groups]].sum(axis=1) <= 1
    masks = masks[keep]
    budget = c.time - masks @ c.hours
    marginal = menu.weights * c.scales * c.rates
    caps = np.where(marginal[:, None, :] > 0, c.caps, 0)
    low = np.zeros((len(menu.weights), len(masks)))
    high = np.broadcast_to(marginal.max(axis=1)[:, None], low.shape).copy()
    for _ in range(52):
        price = (low + high) / 2
        with np.errstate(divide="ignore", invalid="ignore"):
            x = np.clip((marginal[:, None, :] / np.maximum(price[:, :, None], 1e-300) - 1)
                        / np.where(c.rates > 0, c.rates, 1), 0, caps)
        excess = x.sum(axis=2) > budget
        low = np.where(excess, price, low)
        high = np.where(excess, high, price)
    assert np.all(x.sum(axis=2) <= budget + 1e-8)
    # Expand candidate utilities independently of the planner's row formula.
    mixture = ((1 - menu.probabilities[:, :, None]) * c.outcomes[None, :, 0, :]
               + menu.probabilities[:, :, None] * c.outcomes[None, :, 1, :])
    offsets = ((mixture * menu.weights[:, None, :]).sum(axis=2) - c.price * c.dollars) @ masks.T
    values = offsets + (menu.weights[:, None, :] * c.scales * np.log1p(c.rates * x)).sum(axis=2)
    optimum = values.max(axis=1)
    return optimum, np.maximum(1e-8, optimum - offsets.min(axis=1))


def evaluate(planner, tree, optimum, initial, normalized):
    menu, c = planner.menu, planner.case
    totals = dict(points=0., regret=0., worst=0., worst_points=0., changed=0., commitments_changed=0.,
                  signal_changed=0.,
                  queries=0., hours=0., cash=0., queried=0., violations=0, leaves=[])
    probability_sum = np.zeros(len(optimum))

    def visit(node, history, mass):
        if isinstance(node[1], tuple):
            q, branches = node
            assert q in planner.available(history)
            positive = menu.actual[:, q]
            for signal, likelihood in enumerate((1 - positive, positive)):
                visit(branches[signal], planner.extend(history, q, signal), mass * likelihood)
            return
        index, flex = node
        probability_sum[:] += mass
        hours, cash, feasible = planner.resources(tuple(q for q, _ in history))
        subset = planner.subsets[index]
        valid = (feasible[index] and c.feasible(subset)
                 and set(c.pins) <= {c.ids[i] for i in subset}
                 and (flex >= -1e-10).all() and (flex <= c.caps + 1e-10).all()
                 and planner.commit_hours[index] + hours + flex.sum() <= c.time + 1e-10)
        totals["violations"] += int(not valid)
        value = (planner.bets @ planner.mask[index]
                 + menu.weights @ (c.scales * np.log1p(c.rates * flex)) - c.price * cash)
        assert (optimum - value >= -1e-8).all()
        points = np.maximum(0., optimum - value)
        regret = points / planner.span
        probability = mass.sum()
        changed = index != initial[0] or not np.allclose(flex, initial[1], atol=1e-8, rtol=0)
        totals["points"] += mass @ points
        totals["regret"] += mass @ regret
        totals["worst"] = max(totals["worst"], regret[mass > 0].max(initial=0))
        totals["worst_points"] = max(totals["worst_points"], points[mass > 0].max(initial=0))
        if history:
            blind_index, blind_flex = planner.terminal(history, normalized, observed=False)[1]
            signal_changed = index != blind_index or not np.allclose(flex, blind_flex, atol=1e-8, rtol=0)
            totals["signal_changed"] += probability * signal_changed
        totals["commitments_changed"] += probability * (index != initial[0])
        totals["changed"] += probability * changed
        totals["queries"] += probability * len(history)
        totals["queried"] += probability * bool(history)
        totals["hours"] += probability * hours
        totals["cash"] += probability * cash
        totals["leaves"].append(dict(history=history, subset=subset, flex=flex, probability=probability))

    visit(tree, (), menu.prior)
    np.testing.assert_allclose(probability_sum, menu.prior, atol=1e-12, rtol=0)
    assert totals["violations"] == 0
    return totals


def run(split):
    config = MANIFEST[split]
    start = perf_counter_ns()
    destination = ROOT / f"{split}.jsonl.gz"
    with destination.open("wb") as raw, gzip.GzipFile(fileobj=raw, filename="", mode="wb", mtime=0) as stream:
        strata = MANIFEST["strata"]
        for stratum, sequence in zip(strata, np.random.SeedSequence(config["seed"]).spawn(len(strata))):
            for seed in sequence.spawn(config["families"]):
                menu = family(np.random.default_rng(seed), config["shape"], stratum)
                planner = Planner(menu)
                optimum, planner.span = oracle(menu)
                initial = planner.terminal((), False)[1]
                normalized_prior = evaluate(planner, planner.terminal((), True)[1],
                                            optimum, initial, True)["regret"]
                results = {}
                for horizon in MANIFEST["horizons"]:
                    results[horizon] = {}
                    for policy in POLICIES:
                        planner.clear()
                        tick = perf_counter_ns()
                        tree = planner.tree((), horizon, policy)
                        elapsed = (perf_counter_ns() - tick) / 1e6
                        solves = planner.solves
                        row = evaluate(planner, tree, optimum, initial, policy == "regret_reduction")
                        results[horizon][policy] = dict(row, ms=elapsed, solves=solves)
                        if policy == "regret_reduction":
                            row = results[horizon][policy]
                            row["normalized_prior_regret"] = normalized_prior
                        planner.clear()
                stream.write((json.dumps(dict(stratum=stratum, seed=seed.spawn_key, results=results),
                                         default=encode, separators=(",", ":")) + "\n").encode())
            print(split, stratum, round((perf_counter_ns() - start) / 1e9, 1), flush=True)
    runtime = dict(seconds=(perf_counter_ns() - start) / 1e9, python=platform.python_version(),
                   numpy=np.__version__, platform=platform.platform())
    (ROOT / f"{split}-runtime.json").write_text(json.dumps(runtime, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=("development", "heldout"))
    run(parser.parse_args().split)
