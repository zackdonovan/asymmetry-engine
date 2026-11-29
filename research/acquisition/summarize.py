"""Select on development and produce paired family-bootstrap held-out results."""
import argparse
import gzip
import json

import numpy as np

from study import BASELINES, MANIFEST, POLICIES, ROOT, encode


def read(split):
    with gzip.open(ROOT / f"{split}.jsonl.gz", "rt") as stream:
        rows = [json.loads(line) for line in stream]
    assert len({tuple(row["seed"]) for row in rows}) == len(rows)
    grouped = [[row["results"] for row in rows if row["stratum"] == key]
               for key in MANIFEST["strata"]]
    assert all(len(group) == MANIFEST[split]["families"] for group in grouped)
    return grouped


def metric(groups, horizon, field):
    return np.array([[[row[str(horizon)][policy][field] for policy in POLICIES]
                      for row in group] for group in groups])


def select():
    groups = read("development")
    selection = {}
    for horizon in MANIFEST["horizons"]:
        means = metric(groups, horizon, "regret").mean(axis=(0, 1))
        ranking = dict(zip(POLICIES, means))
        selection[horizon] = dict(
            contender=min(POLICIES[len(BASELINES):], key=ranking.get),
            baseline=min(BASELINES, key=ranking.get),
            query_baseline=min(BASELINES[1:], key=ranking.get),
            development_means=ranking)
    return selection


def interval(draws):
    return np.quantile(draws, [.025, .975])


def summarize():
    groups = read("heldout")
    selection = json.loads((ROOT / "selection.json").read_text())
    rng = np.random.default_rng(MANIFEST["bootstrap_seed"])
    n = MANIFEST["heldout"]["families"]
    replicates = MANIFEST["bootstrap_replicates"]
    indices = rng.integers(n, size=(len(groups), replicates, n))
    result = {}
    for horizon in MANIFEST["horizons"]:
        fields = ("points", "regret", "worst", "worst_points", "changed", "commitments_changed",
                  "signal_changed", "queries", "queried", "hours", "cash", "violations", "ms", "solves")
        data = {field: metric(groups, horizon, field) for field in fields}
        own_gain = np.array([[row[str(horizon)]["regret_reduction"]["normalized_prior_regret"]
                              - row[str(horizon)]["regret_reduction"]["regret"] for row in group]
                             for group in groups])
        own_draws = np.array([values[resamples].mean(axis=1)
                              for values, resamples in zip(own_gain, indices)])
        draws = np.array([values[resamples].mean(axis=1)
                          for values, resamples in zip(data["regret"], indices)])
        records = {}
        for j, stratum in enumerate((*MANIFEST["strata"], "aggregate")):
            aggregate = stratum == "aggregate"
            values = {field: matrix.reshape(-1, len(POLICIES)) if aggregate else matrix[j]
                      for field, matrix in data.items()}
            boot = draws.mean(axis=0) if aggregate else draws[j]
            estimates = values["regret"].mean(axis=0)
            records[stratum] = {"policies": {}, "comparisons": {}}
            for i, policy in enumerate(POLICIES):
                row = {field: float(matrix[:, i].mean()) for field, matrix in values.items()}
                row.update(ci=interval(boot[:, i]), max_regret=values["worst"][:, i].max(),
                           max_points=values["worst_points"][:, i].max(),
                           p95_family_worst=np.quantile(values["worst"][:, i], .95),
                           ms_median=np.median(values["ms"][:, i]),
                           ms_p95=np.quantile(values["ms"][:, i], .95),
                           violations=int(values["violations"][:, i].sum()))
                points_saved = values["points"][:, 0].mean() - row["points"]
                row["net_points_saved_per_query"] = points_saved / row["queries"] if row["queries"] else None
                row["net_points_saved_per_hour"] = points_saved / row["hours"] if row["hours"] else None
                records[stratum]["policies"][policy] = row
            diagnostic_draws = own_draws.mean(axis=0) if aggregate else own_draws[j]
            records[stratum]["normalized_objective_acquisition"] = {
                "absolute": own_gain.mean() if aggregate else own_gain[j].mean(),
                "ci": interval(diagnostic_draws)
            }
            chosen = selection[str(horizon)]
            contender = POLICIES.index(chosen["contender"])
            for name in ("baseline", "query_baseline"):
                baseline = POLICIES.index(chosen[name])
                gain = boot[:, baseline] - boot[:, contender]
                relative = estimates[baseline] > 1e-8 and (boot[:, baseline] > 1e-8).all()
                ratio = 1 - estimates[contender] / estimates[baseline] if relative else None
                ratio_ci = interval(gain / boot[:, baseline]) if relative else None
                records[stratum]["comparisons"][name] = dict(
                    policy=chosen[name], contender=chosen["contender"],
                    absolute=estimates[baseline] - estimates[contender], absolute_ci=interval(gain),
                    relative=ratio, relative_ci=ratio_ci,
                    meets_target=bool(ratio is not None and ratio >= MANIFEST["target"]
                                      and ratio_ci[0] > 0))
        result[horizon] = records
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("select", "summarize"))
    phase = parser.parse_args().phase
    result = select() if phase == "select" else summarize()
    path = ROOT / ("selection.json" if phase == "select" else "summary.json")
    path.write_text(json.dumps(result, default=encode, indent=2) + "\n")
