"""Fixed weekly decisions and exact small two-activity optimization."""
from dataclasses import dataclass
from itertools import combinations
import math

import numpy as np
from scipy.optimize import brentq


@dataclass(frozen=True)
class Case:
    version: int
    ids: tuple
    groups: tuple
    pins: tuple
    hours: np.ndarray
    dollars: np.ndarray
    time: int
    cash: int
    scales: np.ndarray
    rates: np.ndarray
    caps: np.ndarray
    outcomes: np.ndarray
    p: np.ndarray
    radius: np.ndarray
    weights: np.ndarray
    price: float

    def checked(self):
        n = len(self.ids)
        if (self.version != 1 or not 0 <= n <= 16 or
                any(not isinstance(i, str) or not i.strip() for i in self.ids) or
                len(set(self.ids)) != n or len(self.groups) != n or
                any(not isinstance(g, str) or not g.strip() for g in self.groups) or
                len(set(self.pins)) != len(self.pins) or not set(self.pins) <= set(self.ids)):
            raise ValueError("invalid schema, IDs, groups or pins")
        fields = [(self.hours, (n,)), (self.dollars, (n,)), (self.scales, (2,)),
                  (self.rates, (2,)), (self.caps, (2,)), (self.outcomes, (n, 2, 2)),
                  (self.p, (n,)), (self.radius, (n,)), (self.weights, (5, 2))]
        if any(x.shape != shape or not np.isfinite(x).all() or (abs(x) > 1e6).any()
               for x, shape in fields):
            raise ValueError("invalid numeric array")
        for x in (self.hours, self.dollars, self.scales, self.rates, self.caps,
                  self.p, self.radius, self.weights, [self.time, self.cash, self.price]):
            if any(not 0 <= value <= 1e6 for value in np.asarray(x).flat):
                raise ValueError("invalid nonnegative quantity")
        if (self.p - self.radius < 0).any() or (self.p + self.radius > 1).any():
            raise ValueError("invalid probability interval")
        pins = [self.ids.index(i) for i in self.pins]
        if not self.feasible(pins):
            raise ValueError("infeasible pins")
        return self

    def feasible(self, subset):
        return (len({self.groups[i] for i in subset}) == len(subset)
                and sum(self.hours[i] for i in subset) <= self.time + 1e-10
                and sum(self.dollars[i] for i in subset) <= self.cash + 1e-10)

    def subsets(self):
        pins = tuple(self.ids.index(i) for i in self.pins)
        available = [i for i in range(len(self.ids)) if i not in pins]
        return [tuple(sorted(pins + subset))
                for k in range(len(available) + 1)
                for subset in combinations(available, k) if self.feasible(pins + subset)]

    def utility_rows(self):
        low = self.p - self.radius
        high = self.p + self.radius
        fail, success = np.moveaxis(self.outcomes, 1, 0)
        base = self.weights @ fail.T - self.price * self.dollars
        slope = self.weights @ (success - fail).T
        return (base + self.p * slope,
                base + np.minimum(low * slope, high * slope),
                base + low * slope, base + high * slope)

    def flex(self, subset):
        remaining = max(0, self.time - sum(self.hours[i] for i in subset))
        caps = np.where((self.rates > 0) & (self.scales > 0), self.caps, 0)
        total = min(remaining, sum(caps))
        return total, max(0., total - caps[1]), min(total, caps[0])


def flex_features(case, total, x):
    return case.scales * np.log1p(case.rates * np.array([x, total - x]))


def stationary(weights, case, total):
    """Root of derivative after multiplying both positive denominators."""
    a, b = weights * case.scales * case.rates
    r, s = case.rates
    denominator = a * s + b * r
    return (a * (1 + s * total) - b) / denominator if denominator else math.inf


def envelope(case, subset, offsets, weights):
    """Maximize the lower envelope of log rows by enumerating its critical points."""
    total, low, high = case.flex(subset)
    def rows(x):
        return offsets + weights @ flex_features(case, total, x)

    points = [low, high]
    if low < high:
        points.extend(x for w in weights if low < (x := stationary(w, case, total)) < high)
        for i, j in combinations(range(len(weights)), 2):
            def difference(x):
                return (offsets[i] - offsets[j] +
                        (weights[i] - weights[j]) @ flex_features(case, total, x))
            middle = stationary(weights[i] - weights[j], case, total)
            edges = [low, middle, high] if low < middle < high else [low, high]
            points.extend(edges)
            for left, right in zip(edges, edges[1:]):
                if difference(left) * difference(right) < 0:
                    points.append(brentq(difference, left, right, xtol=1e-13))
    score, x = max((float(min(rows(x))), -x) for x in points)
    return score, (-x, total + x)


def choose(case, subsets, decisions):
    """Break numerical ties by less commitment time, then sorted IDs."""
    top = max(result[0] for result in decisions)
    indices = [i for i, result in enumerate(decisions) if top - result[0] <= 1e-10]
    index = min(indices, key=lambda i: (sum(case.hours[list(subsets[i])]),
                                       tuple(sorted(case.ids[j] for j in subsets[i]))))
    return subsets[index], decisions[index][1], decisions[index][0]
