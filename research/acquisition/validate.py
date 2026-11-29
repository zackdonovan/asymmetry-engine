"""Independent bounded scalar and exhaustive acquisition checks."""
from functools import cache
from itertools import product
import json
from time import perf_counter

import numpy as np
from scipy.optimize import minimize_scalar

from study import MANIFEST, Menu, Planner, ROOT, family, oracle
from model import Case


def scalar_reference(menu, masses, history):
    """Enumerate binary masks directly and minimize each feasible negative utility."""
    c = menu.case
    hours = sum(menu.hours[q] for q, _ in history)
    cash = sum(menu.cash[q] for q, _ in history)
    weights = (masses[:, None] * menu.weights).sum(axis=0)
    effects = c.outcomes[:, 0, :] + menu.probabilities[:, :, None] * (
        c.outcomes[:, 1, :] - c.outcomes[:, 0, :])
    bet_values = np.einsum("z,zid,zd->i", masses, effects, menu.weights)
    best = -np.inf
    for mask in product((False, True), repeat=len(c.ids)):
        selected = np.flatnonzero(mask)
        if not set(c.pins) <= {c.ids[i] for i in selected}:
            continue
        if len({c.groups[i] for i in selected}) != len(selected):
            continue
        cost = cash + c.dollars[selected].sum()
        remaining = c.time - hours - c.hours[selected].sum()
        if cost > c.cash or remaining < 0:
            continue
        offset = bet_values[selected].sum() - c.price * cost * masses.sum()
        cap = np.where(weights * c.scales * c.rates > 0, c.caps, 0)
        total = min(cap.sum(), remaining)
        lower, upper = max(0, total - cap[1]), min(cap[0], total)

        def loss(first):
            utility = weights @ (c.scales * np.log1p(c.rates * [first, total - first]))
            return -(offset + utility)

        candidates = [loss(lower), loss(upper)]
        if upper > lower:
            candidates.append(minimize_scalar(loss, bounds=(lower, upper), method="bounded",
                                              options={"xatol": 1e-13}).fun)
        best = max(best, -min(candidates))
    return best


def exhaustive(menu, span, normalized, horizon):
    # Unnormalized joint masses let us sum leaf utilities directly. Enumerate
    # every feasible first query and independently optimize each continuation.
    @cache
    def visit(history, steps):
        masses = menu.prior.copy()
        for q, y in history:
            likelihood = menu.assumed[:, q]
            masses *= likelihood if y else 1 - likelihood
        objective = masses / span if normalized else masses
        best = scalar_reference(menu, objective, history)
        if steps and np.isfinite(best):
            for q in range(len(menu.hours)):
                if any(previous == q for previous, _ in history):
                    continue
                continuation = sum(visit(tuple(sorted((*history, (q, y)))), steps - 1)
                                   for y in (0, 1))
                best = max(best, continuation)
        return best
    return visit((), horizon)


def check_complementarity():
    """Each bit alone is worthless. Its parity with the other bit is useful."""
    c = Case(1, ("bet",), ("bet",), (), np.array([1]), np.array([0]), 2, 1,
             np.zeros(2), np.ones(2), np.zeros(2), np.array([[[-1, -1], [1, 1]]]),
             np.array([.5]), np.array([.25]), np.ones((5, 2)), 1.).checked()
    bits = np.array(list(product((0, 1), repeat=2)))
    probabilities = (.25 + .5 * (bits[:, 0] != bits[:, 1]))[:, None]
    signals = .1 + .8 * bits
    menu = Menu(c, np.full(4, .25), np.ones((4, 2)), probabilities, bits, signals,
                signals, np.zeros(2), np.full(2, .05), np.arange(2))
    planner = Planner(menu)
    _, planner.span = oracle(menu)
    assert planner.search((), 2, "evsi")[1] is None
    score, query = planner.search((), 2, "lookahead")
    assert query == 0
    np.testing.assert_allclose(score, .22, atol=1e-10, rtol=0)
    np.testing.assert_allclose(score, exhaustive(menu, planner.span, False, 2),
                               atol=1e-10, rtol=0)
    planner.clear()
    return score


def check():
    start = perf_counter()
    rng = np.random.default_rng(790711)
    errors = dict(truth=0., terminal=0., evsi=0., regret_reduction=0., lookahead=0.)
    counts = dict.fromkeys(errors, 0)

    def compare(key, actual, expected):
        delta = abs(actual - expected)
        assert delta <= 1e-8 * max(1, abs(expected)), (key, actual, expected)
        errors[key] = max(errors[key], delta)
        counts[key] += 1

    for stratum in MANIFEST["strata"]:
        for i in range(32):
            menu = family(rng, [2, 4], stratum)
            planner = Planner(menu)
            optimum, planner.span = oracle(menu)
            state = rng.integers(len(optimum))
            masses = np.zeros(len(optimum))
            masses[state] = 1
            compare("truth", optimum[state], scalar_reference(menu, masses, ()))
            for normalized in (False, True):
                history = ()
                for _ in range(3):
                    masses = planner.belief(history)
                    if normalized:
                        masses = masses / planner.span
                    compare("terminal", planner.terminal(history, normalized)[0],
                            scalar_reference(menu, masses, history))
                    eligible = planner.available(history)
                    if not eligible:
                        break
                    history = planner.extend(history, int(rng.choice(eligible)), int(rng.integers(2)))
            for policy, depth in (("evsi", 1), ("regret_reduction", 1), ("lookahead", 2)):
                if i < 3:
                    compare(policy, planner.search((), depth, policy)[0],
                            exhaustive(menu, planner.span, policy == "regret_reduction", depth))
            if stratum in ("uninformative", "unaffordable"):
                for policy in ("evsi", "lookahead"):
                    assert planner.search((), 2, policy)[1] is None
            assert planner.search((), 2, "lookahead")[0] >= planner.search((), 1, "evsi")[0] - 1e-10
            planner.clear()
    return dict(counts=counts, max_absolute_errors=errors,
                complementarity_lookahead_points=check_complementarity(),
                seconds=perf_counter() - start)


if __name__ == "__main__":
    report = check()
    (ROOT / "validation.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report)
