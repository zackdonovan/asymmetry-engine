"""Independent oracles and adversarial contract checks."""
from dataclasses import replace
from itertools import product
import json
import subprocess
import time

import numpy as np
from scipy.optimize import linprog, minimize, minimize_scalar

from benchmark import ROOT, PROTOCOL, encode, generate, solve
from model import envelope

TOL = PROTOCOL["score_tolerance"]


def compare(actual, reference):
    assert abs(actual - reference) <= TOL * max(1, abs(reference)), (actual, reference)
    return abs(actual - reference)


def allocation_oracle(activities, budget):
    a, b = activities
    total = min(budget, sum(item["cap"] for item in activities
                            if item["scale"] and item["rate"]))
    lo = max(0., total - (b["cap"] if b["scale"] and b["rate"] else 0))
    hi = min(total, a["cap"] if a["scale"] and a["rate"] else 0)

    def value(h):
        return sum(item["scale"] * np.log1p(item["rate"] * x)
                   for item, x in zip(activities, h))

    points = [lo, hi]
    if lo < hi:
        fit = minimize_scalar(lambda u: -value([u, total-u]), bounds=(lo, hi),
                              method="bounded", options={"xatol": 1e-12})
        assert fit.success
        points.append(fit.x)
    return max(value([u, total-u]) for u in points), value


def kkt(activities, x, budget):
    assert all(0 <= h <= a["cap"] + TOL for h, a in zip(x, activities))
    assert sum(x) <= budget + TOL
    marginals = [a["scale"] * a["rate"] / (1 + a["rate"] * h)
                 for h, a in zip(x, activities)]
    lower = max([0.] + [g for a, h, g in zip(activities, x, marginals) if h < a["cap"] - TOL])
    upper = min([float("inf")] + [g for h, g in zip(x, marginals) if h > TOL])
    residual = max(0., lower-upper, lower if sum(x) < budget - TOL else 0.)
    assert residual <= TOL * max(1, *marginals)
    return residual


def bridge_request(case):
    domains = ["a", "b"]
    activities = [{"scale": s, "rate": r, "cap": c, "domain": d}
                  for s, r, c, d in zip(case.scales, case.rates, case.caps, domains)]
    entries = []
    for i, ident in enumerate(case.ids):
        # Split failure mass over two identical outcomes to exercise simplex allocation.
        entries.append(dict(id=ident, exclusiveGroup=case.groups[i],
                            action=dict(name=ident, hours=case.hours[i], dollars=case.dollars[i],
                                        scenarios=[dict(probability=p, low=p-r, high=p+r,
                                                        outcome=dict(immediate=dict(zip(domains, y)), future={}))
                                                   for p, r, y in zip(
                                                       [(1-case.p[i])/2]*2 + [case.p[i]],
                                                       [case.radius[i]/2]*2 + [case.radius[i]],
                                                       [case.outcomes[i, 0]]*2 + [case.outcomes[i, 1]])])))
    data = dict(alternative=dict(hours=0, dollars=0, scenarios=[]), opportunities=entries)
    profiles = [dict(weights=dict(zip(domains, w)), money_cost_per_dollar=case.price,
                     future_multiplier=1) for w in case.weights]
    scoring = dict(profiles=profiles, opportunities=[dict(name=i) for i in case.ids],
                   alternative_violations=[])
    return dict(data=data, scoring=scoring, plan=dict(hours=case.time, objective="downside",
                                                    activities=activities, reserve=case.pins))


def portfolio_oracle(case, request):
    """Independent mask traversal and numerical flex optimizer, including every tie."""
    seen = []
    central = []
    robust = []
    profiles = request["scoring"]["profiles"]
    rows = request["data"]["opportunities"]
    base_activities = request["plan"]["activities"]

    def opt(profile, remaining):
        activities = [dict(a, scale=a["scale"] * profile["weights"][a["domain"]])
                      for a in base_activities]
        return allocation_oracle(activities, remaining)[0]

    baseline = [opt(profile, case.time) for profile in profiles]
    for mask in range(1 << len(rows)):
        subset = tuple(i for i in range(len(rows)) if mask & (1 << i))
        selected = [rows[i] for i in subset]
        groups = [x["exclusiveGroup"] for x in selected]
        used = sum(x["action"]["hours"] for x in selected)
        if (len(set(groups)) != len(groups) or not set(case.pins) <= {x["id"] for x in selected}
                or used > case.time or sum(x["action"]["dollars"] for x in selected) > case.cash):
            continue
        seen.append(subset)
        scores = []
        for k, profile in enumerate(profiles):
            nominal = downside = 0.
            for entry in selected:
                action = entry["action"]
                scenarios = action["scenarios"]
                a, b = (sum(profile["weights"][d] * scenarios[j]["outcome"]["immediate"][d]
                            for d in ("a", "b")) - action["dollars"] * case.price for j in (0, 2))
                success = scenarios[2]
                nominal += a + (b-a) * success["probability"]
                downside += min(a + (b-a)*success["low"], a + (b-a)*success["high"])
            flex = opt(profile, case.time-used) - baseline[k]
            scores.append((nominal + flex, downside + flex))
        central.append(scores[0][0])
        robust.append(min(min(pair) for pair in scores))
    return seen, max(central), max(robust)


def fixed_oracle(case):
    """Independent epigraph solve and first-order LP upper certificate per subset."""
    central, worst, _, _ = case.utility_rows()
    fallback = envelope(case, (), [0.], case.weights[:1])[1]
    f0 = case.weights @ (case.scales * np.log1p(case.rates * fallback))
    best = -np.inf
    for subset in case.subsets():
        offsets = worst[:, list(subset)].sum(axis=1) - f0
        residual = case.time - sum(case.hours[list(subset)])
        curves = case.weights * case.scales
        def values(x):
            return offsets + curves @ np.log1p(case.rates * x)
        def gradients(x):
            return curves * case.rates / (1 + case.rates*x)
        fit = minimize(lambda y: -y[2], np.r_[0., 0., min(offsets)], method="SLSQP",
                       jac=lambda y: [0., 0., -1.],
                       bounds=[(0., c) for c in case.caps] + [(None, None)],
                       constraints=[dict(type="ineq", fun=lambda y: residual - sum(y[:2]),
                                         jac=lambda y: [-1., -1., 0.]),
                                    dict(type="ineq", fun=lambda y: values(y[:2]) - y[2],
                                         jac=lambda y: np.c_[gradients(y[:2]), -np.ones(5)])],
                       options={"ftol": 1e-11})
        x = fit.x[:2]
        assert sum(x) <= residual + TOL, fit.message
        lower = min(values(x))
        matrix = [[1., 1., 0.]]
        limits = [residual]
        for _ in range(80):
            g = gradients(x)
            matrix.extend(np.c_[-g, np.ones(5)])
            limits.extend(values(x) - g @ x)
            lp = linprog([0., 0., -1.], A_ub=matrix, b_ub=limits,
                         bounds=[(0., c) for c in case.caps] + [(None, None)],
                         method="highs", options={"primal_feasibility_tolerance": 1e-10,
                                                   "dual_feasibility_tolerance": 1e-10})
            assert lp.success
            x = lp.x[:2]
            lower = max(lower, min(values(x)))
            if -lp.fun - lower <= 1e-10 * max(1, abs(lower)):
                break
        compare(lower, -lp.fun)
        best = max(best, lower)
    return best


def main():
    started = time.perf_counter()
    rng = np.random.default_rng(PROTOCOL["validation"]["seed"])
    proc = subprocess.Popen(["node", str(ROOT / "legacy.cjs")], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, text=True)
    def call(data):
        proc.stdin.write(json.dumps(data, default=encode) + "\n")
        proc.stdin.flush()
        reply = json.loads(proc.stdout.readline())
        assert "error" not in reply, reply
        return reply
    summaries = []
    count = PROTOCOL["validation"]["cases"]
    for index in range(count):
        n = rng.integers(1, 7)
        center = rng.dirichlet(np.ones(n))
        lower = center * rng.random(n)
        upper = center + (1-center) * rng.random(n)
        if index % 8 == 0:
            lower = upper = center
        values = rng.uniform(-100, 100, n) if index % 8 != 1 else np.ones(n)
        scenarios = [dict(low=l, high=h) for l, h in zip(lower, upper)]
        case = generate(rng, [1, 5], "tight" if index % 2 else "nominal")
        case = replace(case, cash=100)
        if index % 8 == 0:
            case = replace(case, rates=np.zeros(2))
        if index % 8 == 1:
            case = replace(case, scales=np.zeros(2))
        if index % 8 == 2:
            case = replace(case, caps=np.ones(2))
        if index % 8 == 3:
            case = replace(case, time=0)
        if index % 8 == 4:
            candidates = [i for i in range(len(case.ids)) if case.feasible((i,))]
            if candidates:
                case = replace(case, pins=(case.ids[candidates[0]],))
        case.checked()
        request = bridge_request(case)
        activities = request["plan"]["activities"]
        result = call(dict(values=values, scenarios=scenarios, activities=activities,
                           plan=dict(hours=case.time)))
        errors = {}
        for i, sign in enumerate((1, -1)):
            lp = linprog(sign*values, A_eq=[np.ones(n)], b_eq=[1.],
                         bounds=list(zip(lower, upper)), method="highs")
            assert lp.success
            errors[f"simplex_{i}"] = compare(result["bounds"][i], sign*lp.fun)
        optimum, value = allocation_oracle(activities, case.time)
        errors["allocation"] = compare(value(result["allocation"]), optimum)
        errors["kkt"] = kkt(activities, result["allocation"], case.time)
        masks, central, robust = portfolio_oracle(case, request)
        assert set(masks) == set(case.subsets())
        legacy = call(request)
        assert len(masks) == legacy["combinations"]
        errors["portfolio_robust"] = compare(legacy["best"][0]["worst"], robust)
        errors["portfolio_central"] = compare(max(row["central"] for row in legacy["winners"]), central)
        for plan in legacy["best"]:
            subset = tuple(sorted(case.ids.index(i) for i in plan["ids"]))
            assert subset in masks
            x = [a["hours"] for a in plan["allocation"]]
            assert sum(x) + plan["hours"] <= case.time + TOL
            kkt(activities, x, case.time - plan["hours"])
        if index < 64:
            unpinned = replace(case, pins=(), cash=3)
            masks, _, _ = portfolio_oracle(unpinned, bridge_request(unpinned))
            assert set(masks) == set(unpinned.subsets())
            _, policies = solve(unpinned)
            errors["fixed"] = compare(policies["fixed"][2], fixed_oracle(unpinned))
        summaries.append(dict(index=index, errors=errors))
    proc.stdin.close()
    assert proc.wait() == 0
    case = generate(rng, [3, 3], "nominal")
    invalid = {
        "version": replace(case, version=0),
        "duplicate_id": replace(case, ids=("same",)*3),
        "unknown_pin": replace(case, pins=("missing",)),
        "exclusive_pins": replace(case, pins=case.ids[:2]),
        "cash_pins": replace(case, pins=case.ids[:1], dollars=np.full(3, 1), cash=0),
        "time_pins": replace(case, pins=case.ids[:1], hours=np.full(3, 1), time=0),
        "malformed_shape": replace(case, outcomes=np.zeros(3)),
        "overflow": replace(case, weights=np.full((5, 2), 1e308)),
        "nan": replace(case, rates=np.full(2, np.nan)),
        "probability_order": replace(case, radius=np.ones(3)),
    }
    for name, malformed in invalid.items():
        try:
            malformed.checked()
        except ValueError:
            continue
        raise AssertionError(name)
    result = dict(cases=summaries, invalid_rejected=list(invalid),
                  seconds=time.perf_counter()-started,
                  max_errors={key:max(row["errors"].get(key, 0) for row in summaries)
                              for key in set().union(*(row["errors"] for row in summaries))})
    (ROOT / "results" / "validation.json").write_text(json.dumps(result, sort_keys=True) + "\n")
    print(count, result["max_errors"], result["seconds"])


if __name__ == "__main__":
    main()
