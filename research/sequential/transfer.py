"""Exploratory transfer to compositions and mechanisms absent from the archive."""
import gzip
import json

import numpy as np

from study import CATALOG, HERE, WAVES, evaluate, historical_fit

TRANSFER_SEED = 20261204
EPISODES = 240
SETTINGS = ("reversal_and_fast_regime", "discovery_prior_shift", "common_outcomes_and_preference")
VARIANTS = ("bayes_ev", "evsi", "historical_evsi", "bank_evsi",
            "trained_bank_evsi", "trained_bank_directed")
METRICS = ("regret", "utility", "late_regret", "brier", "discovery", "probe", "fees")


def tape_for(rng, setting):
    regime, preference = rng.integers(2, size=2)
    shift = int(rng.integers(8, 17))
    tape = []
    for wave in range(WAVES):
        changed = wave >= shift
        if wave:
            regime ^= int(rng.random() < (.32 if changed and setting == SETTINGS[0] else .06))
            preference ^= int(rng.random() < (.24 if setting == SETTINGS[2] else .04))
        visible = tuple(int(i) for i in rng.choice(6, 3, replace=False))
        hidden = int(rng.choice((0, 1, 2, 3) if setting == SETTINGS[1] else (4, 5, 6, 7)))
        probabilities = np.where(CATALOG[list(visible+(hidden,)), 0] == regime, .76, .25)
        shocks = rng.random() if setting == SETTINGS[2] else rng.random(4)
        accuracy = .20 if changed and setting == SETTINGS[0] else .85
        elicitation = .60 if setting == SETTINGS[2] else .85
        probe = int(regime if rng.random() < accuracy else 1-regime)
        answer = int(preference if rng.random() < elicitation else 1-preference)
        tape.append((regime, preference, visible, hidden, shocks < probabilities, probe, answer))
    return tape


def main():
    manifest = json.loads((HERE / "manifest.json").read_text())
    historical = historical_fit(**manifest["history"])
    summary = {}
    with gzip.GzipFile(HERE / "transfer.jsonl.gz", "wb", mtime=0) as output:
        for i, setting in enumerate(SETTINGS):
            scores = {name: [] for name in VARIANTS}
            for episode in range(EPISODES):
                seed = [TRANSFER_SEED, i, episode]
                tape = tape_for(np.random.default_rng(seed), setting)
                row = {"setting": setting, "seed": seed, "policies": {}}
                for name in VARIANTS:
                    # All transfer utilities are additive. Conditional dependence
                    # changes feedback but leaves the additive oracle exact.
                    result = evaluate(tape, "nominal", name, historical, seed+[1])
                    metrics = {k: result[k] for k in METRICS}
                    scores[name].append(metrics)
                    row["policies"][name] = metrics
                output.write((json.dumps(row, separators=(",", ":")) + "\n").encode())
            indices = np.random.default_rng([TRANSFER_SEED, i, 0]).integers(
                EPISODES, size=(4000, EPISODES))
            base = np.array([x["regret"] for x in scores["historical_evsi"]])
            stats = {}
            for name, rows in scores.items():
                stats[name] = {k: float(np.mean([x[k] for x in rows])) for k in METRICS}
                delta = np.array([x["regret"] for x in rows]) - base
                stats[name]["regret_difference_ci95"] = np.quantile(
                    delta[indices].mean(axis=1), [.025, .975]).tolist()
            summary[setting] = stats
            print(setting, EPISODES, flush=True)
    (HERE / "transfer-summary.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()
