"""Read one versioned JSON case from stdin and emit an executable fixed decision."""
import argparse
from dataclasses import fields
import json
import sys

import numpy as np

from benchmark import encode, solve
from model import Case

POLICIES = ("ev", "greedy", "fixed", "fixed_shared", "regret", "regret_shared")
ARRAYS = ("hours", "dollars", "scales", "rates", "caps", "outcomes", "p", "radius", "weights")


def parse(snapshot):
    if not isinstance(snapshot, dict) or set(snapshot) != {field.name for field in fields(Case)}:
        raise ValueError("expected exactly the versioned case fields")
    values = dict(snapshot)
    if type(values["version"]) is not int or any(type(values[k]) not in (int, float)
                                                  for k in ("time", "cash", "price")):
        raise ValueError("invalid version or resource scalar")
    for key in ("ids", "groups", "pins"):
        if not isinstance(values[key], list) or not all(isinstance(v, str) for v in values[key]):
            raise ValueError(f"{key} requires an array of strings")
        values[key] = tuple(values[key])
    if not 1 <= len(values["ids"]) <= 6:
        raise ValueError("the research CLI supports one through six candidates")
    for key in ARRAYS:
        array = np.asarray(values[key])
        if array.dtype.kind not in "fiu":
            raise ValueError(f"{key} requires numeric values")
        values[key] = array
    return Case(**values).checked()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", default="fixed", choices=POLICIES)
    args = parser.parse_args()
    try:
        case = parse(json.load(sys.stdin))
    except (ValueError, TypeError, OverflowError) as error:
        parser.exit(2, f"Invalid snapshot. {error}\n")
    _, policies = solve(case)
    selected, allocation, score, _ = policies[args.policy]
    print(json.dumps(dict(version=1, policy=args.policy,
                          committed_ids=[case.ids[i] for i in selected],
                          flexible_hours=allocation,
                          commitment_hours=sum(case.hours[list(selected)]),
                          commitment_dollars=sum(case.dollars[list(selected)]),
                          objective_score=score), default=encode, allow_nan=False))


if __name__ == "__main__":
    main()
