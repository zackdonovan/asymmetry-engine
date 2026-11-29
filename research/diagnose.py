"""Exploratory decomposition of the frozen policy comparison."""
import json

import numpy as np

from summarize import read

summary = {}
for stratum, families in read("heldout").items():
    shifts = []
    gains_when_changed = []
    losses = []
    by_change = {"commitment": [], "flex_only": []}
    maximin_choices = []
    shared_regret_choices = []
    for family in families:
        pairs = []
        for sample in family["samples"]:
            rows = sample["policies"]
            a, b = rows["ev"], rows["regret_shared"]
            changed = a["subset"] != b["subset"] or np.max(np.abs(np.array(a["x"]) - b["x"])) > 1e-8
            if changed:
                gain = a["normalized"] - b["normalized"]
                pairs.append(gain)
                label = "commitment" if a["subset"] != b["subset"] else "flex_only"
                by_change[label].append(gain)
            maximin_choices.append(rows["fixed"]["subset"] == rows["fixed_shared"]["subset"]
                                   and np.allclose(rows["fixed"]["x"], rows["fixed_shared"]["x"], atol=1e-8))
            shared_regret_choices.append(rows["regret"]["subset"] == b["subset"]
                                         and np.allclose(rows["regret"]["x"], b["x"], atol=1e-8))
        shifts.append(bool(pairs))
        if pairs:
            gains_when_changed.extend(pairs)
            losses.extend(gain < -1e-8 for gain in pairs)
    summary[stratum] = dict(changed_family_share=np.mean(shifts),
                           mean_gain_when_changed=np.mean(gains_when_changed) if gains_when_changed else None,
                           loss_share_when_changed=np.mean(losses) if losses else None,
                           changes={key: dict(draws=len(values), mean_gain=np.mean(values) if values else None)
                                    for key, values in by_change.items()},
                           fixed_joint_agreement=np.mean(maximin_choices),
                           regret_joint_agreement=np.mean(shared_regret_choices))
print(json.dumps(summary, indent=2))
