"""Select on development only and estimate family-cluster uncertainty."""
import argparse
import gzip
import json

import numpy as np

from benchmark import PROTOCOL, ROOT, encode

RESULTS = ROOT / "results"
BASELINES = PROTOCOL["baseline_pool"]
CONTENDERS = PROTOCOL["contenders"]
POLICIES = BASELINES + CONTENDERS


def read(split):
    with gzip.open(RESULTS / f"{split}-raw.jsonl.gz", "rt") as source:
        rows = [json.loads(line) for line in source]
    return {s: [row for row in rows if row["stratum"] == s] for s in PROTOCOL["strata"]}


def metric(rows, name, key):
    return np.array([[sample["policies"][name][key] for sample in row["samples"]]
                     for row in rows])


def write(name, content):
    (RESULTS / f"{name}.json").write_text(json.dumps(content, indent=2, default=encode) + "\n")


def selection(development):
    rows = development[PROTOCOL["primary_stratum"]]
    means = {name: float(metric(rows, name, "normalized").mean()) for name in POLICIES}
    return dict(baseline=min(BASELINES, key=means.get), contender=min(CONTENDERS, key=means.get),
                moderate_means=means)


def interval(values):
    return np.quantile(values, [.025, .975]).tolist()


def summarize(heldout, chosen):
    rng = np.random.default_rng(PROTOCOL["bootstrap"]["seed"])
    n_boot = PROTOCOL["bootstrap"]["replicates"]
    report = {}
    bootstrap_avg = {name: [] for name in POLICIES}
    effects = {}
    for stratum, rows in heldout.items():
        indices = rng.integers(len(rows), size=(n_boot, len(rows)))
        results = {}
        for name in POLICIES:
            norm = metric(rows, name, "normalized")
            samples = norm[indices].reshape(n_boot, -1)
            means = samples.mean(axis=1)
            bootstrap_avg[name].append(means)
            points = metric(rows, name, "points")
            ms = metric(rows, name, "ms")[:, 0]
            results[name] = dict(mean=norm.mean(), mean_ci=interval(means), points=points.mean(),
                                 p95=np.quantile(norm, .95),
                                 p95_ci=interval(np.quantile(samples, .95, axis=1)),
                                 violations=metric(rows, name, "violation").sum(),
                                 median_ms=np.median(ms), p95_ms=np.quantile(ms, .95))
        samples = [sample for row in rows for sample in row["samples"]]
        gap = metric(rows, "legacy", "adaptive_gap")[:, 0]
        report[stratum] = dict(count=len(samples), policies=results,
                               upper_bound_utility=np.mean([s["perfect_information_upper"] for s in samples]),
                               oracle_premium=np.mean([s["oracle_premium"] for s in samples]),
                               independent_coverage=np.mean([s["independent_covered"] for s in samples]),
                               shared_coverage=np.mean([s["shared_covered"] for s in samples]),
                               legacy_mean_gap=np.mean(gap), legacy_max_gap=np.max(gap),
                               legacy_gap_frequency=np.mean(gap > 1e-8))
        baseline, contender = chosen["baseline"], chosen["contender"]
        a, b = (metric(rows, name, "normalized").mean(axis=1) for name in (baseline, contender))
        paired = (a-b)[indices].mean(axis=1)
        baseline_mean = a.mean()
        boot_baseline = a[indices].mean(axis=1)
        floor = PROTOCOL["span_floor"]
        effects[stratum] = dict(
            baseline_mean=baseline_mean, contender_mean=b.mean(),
            absolute=(a-b).mean(), absolute_ci=interval(paired),
            relative=(a-b).mean()/baseline_mean if baseline_mean > floor else None,
            relative_ci=interval(paired/boot_baseline) if min(boot_baseline) > floor else None,
        )
    moderate = effects[PROTOCOL["primary_stratum"]]
    nominal = effects["nominal"]
    nominal_limit = (nominal["baseline_mean"] * (1 + PROTOCOL["maximum_nominal_degradation"])
                     if nominal["baseline_mean"] > PROTOCOL["span_floor"] else PROTOCOL["span_floor"])
    passed = (moderate["relative"] is not None
              and moderate["relative"] >= PROTOCOL["minimum_relative_gain"]
              and moderate["absolute_ci"][0] > 0
              and nominal["contender_mean"] <= nominal_limit
              and all(p["violations"] == 0 for r in report.values() for p in r["policies"].values()))
    aggregate = {name: dict(mean=np.mean([r["policies"][name]["mean"] for r in report.values()]),
                            mean_ci=interval(np.mean(bootstrap_avg[name], axis=0)),
                            points=np.mean([r["policies"][name]["points"] for r in report.values()]),
                            p95=np.quantile(np.concatenate([metric(rows, name, "normalized").ravel()
                                                           for rows in heldout.values()]), .95))
                 for name in POLICIES}
    return dict(selection=chosen, gate_passed=bool(passed), effects=effects, strata=report,
                equal_weight_aggregate=aggregate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["development", "heldout"])
    args = parser.parse_args()
    if args.split == "development":
        result = selection(read("development"))
        write("selection", result)
        print(json.dumps(result, indent=2))
    else:
        chosen = json.loads((RESULTS / "selection.json").read_text())
        result = summarize(read("heldout"), chosen)
        write("heldout-summary", result)
        print(json.dumps(dict(selection=chosen, gate_passed=result["gate_passed"],
                              effects=result["effects"]), indent=2, default=encode))
