"""Run frozen allocation experiments. Call as python research/benchmark.py SPLIT."""
import argparse
import gzip
import json
from dataclasses import asdict
from itertools import product
from pathlib import Path
import platform
import time

import numpy as np

from model import Case, choose, envelope, flex_features

ROOT = Path(__file__).parent
PROTOCOL = json.loads((ROOT / "protocol.json").read_text())


def generate(rng, shape, stratum):
    n = rng.integers(shape[0], shape[1] + 1)
    p = rng.uniform(.20, .78, n)
    hours = rng.integers(0, 5, n)
    dollars = rng.integers(0, 9, n)
    outcomes = np.stack((rng.normal(-.8, 1.5, (n, 2)), rng.gamma(2, 2, (n, 2))), axis=1)
    ids = tuple(f"bet-{i}" for i in range(n))
    groups = tuple("shared" if i < 2 and n > 2 else key for i, key in enumerate(ids))
    time_limit, cash_limit = (4, 7) if stratum == "tight" else (7, 14)
    case = Case(1, ids, groups, (), hours, dollars, time_limit, cash_limit,
                rng.uniform(1, 5, 2), rng.uniform(.3, 1.4, 2), rng.integers(1, 8, 2),
                outcomes, p, np.full(n, .17),
                np.array([[1, 1], [.6, 1], [1, .6], [1.4, 1], [1, 1.4]]), .16)
    return case.checked()


def latent(rng, case, stratum):
    p = case.p
    weights = case.weights[0]
    if stratum in ("moderate", "preference", "tight"):
        weights = case.weights[rng.integers(len(case.weights))]
    if stratum == "moderate":
        p = p + rng.uniform(-.15, .15, len(p))
    if stratum == "misspecified":
        p = np.clip(p + rng.choice([-.30, .30], len(p)), .02, .98)
    if stratum == "correlated":
        p = p + rng.choice([-.12, .12])
    return weights, p, .10 if stratum == "correlated" else 0.


def subset_sum(values, subset):
    return values[..., list(subset)].sum(axis=-1)


def nominal_best(case, subsets, row, weight):
    return choose(case, subsets, [envelope(case, s, [subset_sum(row, s)], weight[None])
                                  for s in subsets])


def solve(case):
    subsets = case.subsets()
    central, independent, low, high = case.utility_rows()
    weights = case.weights
    empty = tuple(sorted(case.ids.index(i) for i in case.pins))
    fallback = envelope(case, empty, [0.], weights[:1])[1]
    fallback_flex = weights @ (case.scales * np.log1p(case.rates * fallback))
    fallback_bet = subset_sum(independent, empty)
    fallback_shared = [subset_sum(rows, empty) + fallback_flex for rows in (low, high)]

    def fixed(shared):
        decisions = []
        for s in subsets:
            if shared:
                offsets = np.r_[subset_sum(low, s) - fallback_shared[0],
                                subset_sum(high, s) - fallback_shared[1]]
                rows = np.tile(weights, (2, 1))
            else:
                # With pins, probability uncertainty for the common bets cancels.
                offsets = subset_sum(independent, tuple(i for i in s if i not in empty)) - fallback_flex
                rows = weights
            decisions.append(envelope(case, s, offsets, rows))
        return choose(case, subsets, decisions)

    def regret(shared):
        n = len(case.ids)
        corners = np.array([[0] * n, [1] * n] if shared else list(product((0, 1), repeat=n)))
        bet_rows = low[:, None, :] + (high - low)[:, None, :] * corners
        selected = np.array([[int(i in s) for i in range(n)] for s in subsets])
        payoffs = bet_rows @ selected.T
        flex = np.array([[envelope(case, s, [0.], w[None])[0] for s in subsets]
                         for w in weights])
        targets = (payoffs + flex[:, None, :]).max(axis=-1)
        # Across corners, each profile has the same flex curve. Keep its worst offset.
        offsets = (payoffs - targets[:, :, None]).min(axis=1)
        decisions = [envelope(case, s, offsets[:, i], weights) for i, s in enumerate(subsets)]
        return choose(case, subsets, decisions)

    def legacy():
        baseline = np.array([envelope(case, empty, [0.], w[None])[0] for w in weights])
        reported = []
        executed = []
        for s in subsets:
            rows = [envelope(case, s, [0.], w[None]) for w in weights]
            bets = subset_sum(independent, s) - fallback_bet
            reported.append((min(bets + np.array([row[0] for row in rows]) - baseline), rows[0][1]))
            executed.append(min(bets + weights @ (case.scales * np.log1p(case.rates * rows[0][1])) - baseline))
        s, x, score = choose(case, subsets, reported)
        return s, x, score - executed[subsets.index(s)]

    def greedy():
        s = empty
        score, x = envelope(case, s, [subset_sum(central[0], s)], weights[:1])
        while True:
            moves = []
            for i in range(len(case.ids)):
                trial = tuple(sorted((*s, i)))
                if i not in s and case.feasible(trial):
                    value, allocation = envelope(case, trial, [subset_sum(central[0], trial)], weights[:1])
                    cost = case.hours[i] / max(1, case.time) + case.dollars[i] / max(1, case.cash)
                    if value > score + 1e-10:
                        moves.append((-(value - score) / max(cost, 1e-10), case.ids[i], trial, value, allocation))
            if not moves:
                return s, x, score
            _, _, s, score, x = min(moves)

    policies = {
        "all_flex": lambda: (empty, fallback, 0.), "greedy": greedy,
        "ev": lambda: nominal_best(case, subsets, central[0], weights[0]),
        "legacy": legacy, "fixed": lambda: fixed(False), "regret": lambda: regret(False),
        "fixed_shared": lambda: fixed(True), "regret_shared": lambda: regret(True),
    }
    decisions = {}
    for name, policy in policies.items():
        start = time.perf_counter_ns()
        decisions[name] = (*policy(), (time.perf_counter_ns() - start) / 1e6)
    return subsets, decisions


def evaluate(case, subsets, decisions, weights, p, shock):
    n = len(case.ids)
    fail, success = np.moveaxis(case.outcomes, 1, 0)
    bad = fail @ weights - case.price * case.dollars
    delta = (success - fail) @ weights
    row = bad + delta * p
    mask = np.array([[int(i in s) for i in range(n)] for s in subsets])
    flex = np.array([envelope(case, s, [0.], weights[None])[0] for s in subsets])
    oracle = float(max(mask @ row + flex))
    worst = float(min(mask @ row))
    span = max(PROTOCOL["span_floor"], oracle - worst)
    outcomes = np.array(list(product((0, 1), repeat=n)))
    joint = sum(np.prod(np.where(outcomes, q, 1 - q), axis=1)
                for q in [p - shock, p + shock]) / 2
    upper = float(joint @ ((bad + outcomes * delta) @ mask.T + flex).max(axis=1))
    assert upper >= oracle - 1e-8 and abs(sum(joint) - 1) < 1e-10
    rows = {}
    for name, (s, x, gap, ms) in decisions.items():
        value = subset_sum(row, s) + weights @ (case.scales * np.log1p(case.rates * x))
        feasible = (case.feasible(s) and set(case.pins) <= {case.ids[i] for i in s}
                    and np.all(np.array(x) >= -1e-10) and np.all(np.array(x) <= case.caps + 1e-10)
                    and sum(case.hours[list(s)]) + sum(x) <= case.time + 1e-10)
        assert oracle - value > -1e-8
        rows[name] = dict(points=max(0., oracle-value), normalized=max(0., oracle-value)/span,
                          violation=int(not feasible), ms=ms, subset=s, x=x)
        if name == "legacy":
            rows[name]["adaptive_gap"] = gap
    preference_covered = any(np.array_equal(w, weights) for w in case.weights)
    scaled_shift = (p - case.p) / case.radius
    independent_covered = preference_covered and max(abs(scaled_shift)) <= 1 + 1e-10
    return dict(policies=rows, truth_optimum=oracle, perfect_information_upper=upper,
                oracle_premium=upper-oracle, span=span, weights=weights, p=p, shock=shock,
                independent_covered=bool(independent_covered),
                shared_covered=bool(independent_covered and np.ptp(scaled_shift) < 1e-10))


def encode(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(type(value))


def run(split):
    cfg = PROTOCOL[split]
    start = time.perf_counter()
    with (ROOT / "results" / f"{split}-raw.jsonl.gz").open("wb") as raw:
        with gzip.GzipFile(fileobj=raw, filename="", mode="wb", mtime=0) as stream:
            for stratum, sequence in zip(PROTOCOL["strata"], np.random.SeedSequence(cfg["seed"]).spawn(6)):
                for family, seed in enumerate(sequence.spawn(cfg["families"])):
                    rng = np.random.default_rng(seed)
                    case = generate(rng, cfg["shape"], stratum)
                    subsets, decisions = solve(case)
                    samples = [evaluate(case, subsets, decisions, *latent(rng, case, stratum))
                               for _ in range(cfg["siblings"])]
                    row = dict(stratum=stratum, family=family, spawn_key=seed.spawn_key,
                               case=asdict(case), samples=samples)
                    stream.write((json.dumps(row, default=encode) + "\n").encode())
                print(split, stratum, round(time.perf_counter() - start, 2), flush=True)
    result = dict(seconds=time.perf_counter()-start, python=platform.python_version(),
                  machine=platform.machine(), system=platform.platform())
    (ROOT / "results" / f"{split}-runtime.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["development", "heldout"])
    run(parser.parse_args().split)
