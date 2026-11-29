"""Paired episode-bootstrap analysis and frozen development selection."""
import argparse
import gzip
import json

import numpy as np

from study import HERE, POLICIES, SCENARIOS

BASELINES = ("greedy", "static_ev", "thompson", "bayes_ev", "evsi", "lookahead",
             "historical_evsi", "probe_blind")
CONTENDERS = ("bank_ev", "bank_evsi", "bank_lookahead", "sentinel", "directed",
              "trained_bank_evsi", "trained_bank_directed")
ENDPOINTS = ("regret", "utility", "late_regret", "brier", "late_brier", "log_loss")


def load(split):
    with gzip.open(HERE / f"{split}.jsonl.gz", "rt") as stream:
        rows = [json.loads(line) for line in stream]
    result = {s: [row for row in rows if row["scenario"] == s] for s in SCENARIOS}
    expected = json.loads((HERE / "manifest.json").read_text())[split]
    for s, cases in result.items():
        assert [r["episode"] for r in cases] == list(range(expected["episodes_per_scenario"]))
        assert all(set(r["policies"]) == set(POLICIES) for r in cases)
        assert all(r["seed"] == [expected["seed"], SCENARIOS.index(s), r["episode"]] for r in cases)
    return result


def select(rows):
    means = {p: float(np.mean([np.mean([r["policies"][p]["regret"] for r in cases])
                              for cases in rows.values()])) for p in POLICIES}
    return {"baseline": min(BASELINES, key=means.get),
            "contender": min(CONTENDERS, key=means.get), "mean_regret": means}


def policy_metrics(cases, name):
    samples = [r["policies"][name] for r in cases]
    result = {k: float(np.mean([r[k] for r in samples]))
              for k in samples[0] if k not in ("calibration_bins", "waves")}
    bins = np.sum([r["calibration_bins"] for r in samples], axis=0)
    result["calibration_bins"] = bins.tolist()
    result["waves"] = np.mean([r["waves"] for r in samples], axis=0).tolist()
    result["ece"] = float(np.abs(bins[:, 1]-bins[:, 2]).sum()/bins[:, 0].sum())
    result["p95_regret"] = float(np.quantile([r["regret"] for r in samples], .95))
    result["p05_utility"] = float(np.quantile([r["utility"] for r in samples], .05))
    for metric, resource in (("utility_per_hour", "hours"), ("utility_per_cash", "cash")):
        result[metric] = result["utility"]/result[resource] if result[resource] else None
    return result


def analyze(rows, selection, bootstrap):
    rng = np.random.default_rng(bootstrap["seed"])
    paired = {s: rng.integers(len(cases), size=(bootstrap["replicates"], len(cases)))
              for s, cases in rows.items()}
    baseline = selection["baseline"]
    results = {}
    for name in POLICIES:
        strata = {s: policy_metrics(cases, name) for s, cases in rows.items()}
        aggregate = policy_metrics([r for cases in rows.values() for r in cases], name)
        comparisons = {}
        for metric in ENDPOINTS:
            stats = {}
            subject_boot, comparator_boot, subject, comparator = [], [], [], []
            for s, cases in rows.items():
                a, b = (np.array([r["policies"][p][metric] for r in cases])
                        for p in (name, baseline))
                x, y = a[paired[s]].mean(axis=1), b[paired[s]].mean(axis=1)
                subject_boot.append(x)
                comparator_boot.append(y)
                subject.append(a.mean())
                comparator.append(b.mean())
                stats[s] = {"difference": float(a.mean()-b.mean()),
                            "ci95": np.quantile(x-y, [.025, .975]).tolist()}
            x, y = np.mean(subject_boot, axis=0), np.mean(comparator_boot, axis=0)
            stats["aggregate"] = {"difference": float(np.mean(subject)-np.mean(comparator)),
                                  "ci95": np.quantile(x-y, [.025, .975]).tolist()}
            if metric == "regret":
                stats["aggregate"]["relative_reduction"] = float(1-np.mean(subject)/np.mean(comparator))
                stats["aggregate"]["relative_ci95"] = np.quantile(1-x/y, [.025, .975]).tolist()
            comparisons[metric] = stats
        results[name] = {"aggregate": aggregate, "strata": strata, "versus_baseline": comparisons}
    return {"selection": selection, "policies": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("select", "summarize"))
    args = parser.parse_args()
    selection_file = HERE / "selection.json"
    if args.mode == "select":
        output = select(load("development"))
        path = selection_file
    else:
        manifest = json.loads((HERE / "manifest.json").read_text())
        output = analyze(load("heldout"), json.loads(selection_file.read_text()), manifest["bootstrap"])
        path = HERE / "summary.json"
    path.write_text(json.dumps(output, indent=2) + "\n")
