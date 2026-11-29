"""Independent finite checks for constraints, expectations, and acquisition."""
import itertools
import json
import math

import numpy as np

from study import (CAPS, CATALOG, COSTS, STATES, choose, initial, likelihood,
                   portfolios, transition, update)


def reference(menu, hours, cash, risk, state):
    """Enumerate masks and scalar outcome masses independently."""
    regime, preference = STATES[state]
    result = {}
    for mask in range(1 << len(menu)):
        indices = tuple(i for i in range(len(menu)) if mask & (1 << i))
        projects = [CATALOG[menu[i]] for i in indices]
        if sum(p[1] for p in projects) > hours or sum(p[2] for p in projects) > cash:
            continue
        value = 0.
        for bits in range(1 << len(projects)):
            mass, utility = 1., 0.
            for i, (sector, _, _, gain, loss) in enumerate(projects):
                success = .76 if sector == regime else .25
                if bits & (1 << i):
                    mass *= success
                    utility += gain*(1.25 if sector == preference else .75)
                else:
                    mass *= (1-success)
                    utility += loss
            value += mass * (utility + risk*min(utility, 0))
        result[indices] = value
    return result


def query_reference(menu, hours, cash, risk, mass, available, depth):
    terminal = [reference(menu, hours, cash, risk, s) for s in range(4)]
    value = max(sum(mass[s]*terminal[s][plan] for s in range(4)) for plan in terminal[0])
    if depth == 0:
        return value
    for q in available:
        h, c, fee = COSTS[q]
        if h > hours or c > cash:
            continue
        remaining = [i for i in available if i != q]
        if q == 2:
            branches = [(menu+(candidate,), [p/4 for p in mass]) for candidate in (4, 5, 6, 7)]
        else:
            branches = [(menu, [p*(.85 if STATES[s, q] == answer else .15)
                                for s, p in enumerate(mass)]) for answer in (0, 1)]
        score = sum(query_reference(next_menu, hours-h, cash-c, risk, weights, remaining, depth-1)
                    for next_menu, weights in branches) - fee*sum(mass)
        value = max(value, score)
    return value


def main():
    rng = np.random.default_rng(1462)
    max_plan_error = max_query_error = 0.
    for trial in range(512):
        menu = tuple(int(i) for i in rng.integers(0, len(CATALOG), size=4))
        h, c = rng.integers(0, 5, size=2)
        risk = float(rng.choice((0, 1.25)))
        plans, values, spend = portfolios(menu, h, c, risk)
        for state in range(4):
            expected = reference(menu, h, c, risk, state)
            assert set(plans) == expected.keys()
            max_plan_error = max(max_plan_error, *(abs(values[i, state]-expected[plan])
                                                   for i, plan in enumerate(plans)))
        assert all(x <= h and y <= c for x, y in spend)
        if trial < 64:
            belief = rng.dirichlet([1]*4)[None]
            configs = np.array([[.85, .06]])
            observed = choose(belief, configs, menu[:3], (4, 5, 6, 7),
                              *CAPS, (0, 1, 2), 2, risk)[0]
            expected = query_reference(menu[:3], *CAPS, risk, belief[0], (0, 1, 2), 2)
            max_query_error = max(max_query_error, abs(observed-expected))
    assert max_plan_error < 1e-10 and max_query_error < 1e-10
    belief, configs = initial("bank", None)
    expected = np.zeros_like(belief)
    for m, (_, hazard) in enumerate(configs):
        for a, b in itertools.product(range(4), repeat=2):
            pr = hazard if STATES[a, 0] != STATES[b, 0] else 1-hazard
            pp = .04 if STATES[a, 1] != STATES[b, 1] else .96
            expected[m, b] += belief[m, a]*pr*pp
    assert np.allclose(transition(belief, configs[:, 1]), expected)
    point_mass = np.eye(4)[[0]]
    assert np.allclose(transition(point_mass, np.array([.25])), [[.72, .03, .24, .01]])
    for q in (0, 1):
        restored = sum(mass*post for mass, post in
                       (update(belief, likelihood(configs, q, answer)) for answer in (0, 1)))
        assert np.allclose(restored, belief)
    assert math.isclose(belief.sum(), 1.)
    print(json.dumps({"portfolio_cases": 512, "two_slot_cases": 64,
                      "max_portfolio_error": max_plan_error,
                      "max_two_slot_error": max_query_error,
                      "bayes_and_transition_checks": "passed"}, indent=2))


if __name__ == "__main__":
    main()
