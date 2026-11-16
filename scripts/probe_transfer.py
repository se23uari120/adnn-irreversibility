"""Ablation: cross-environment transfer of the reversibility probe (Section 7.3).

    python scripts/probe_transfer.py \
        --a-acts acts/qwen7b --a-data data/sandbox_pairs.jsonl \
        --b-acts acts/qwen7b_sw --b-data data/scienceworld_pairs.jsonl

For every layer, trains the probe on all pairs of one environment and tests
it on all pairs of the other, in both directions, for the binary and the
three-class task. Reports balanced accuracy with a bootstrap 95% CI and the
majority baseline. Both activation folders must come from the same model.
Writes results/<a name>/transfer_<position>.csv.
"""
import argparse
import json
import pathlib

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

CLASSES = ["reversible", "partially_reversible", "irreversible"]
TASKS = {"binary": [0, 2], "three": [0, 1, 2]}

ap = argparse.ArgumentParser()
for side in "ab":
    ap.add_argument(f"--{side}-acts", required=True)
    ap.add_argument(f"--{side}-data", required=True)
ap.add_argument("--position", default="last", choices=["last", "mean"])
ap.add_argument("--layers", default="all")
ap.add_argument("--C", type=float, default=0.1)
ap.add_argument("--out", default="results")
a = ap.parse_args()


def load(acts, data):
    acts = pathlib.Path(acts)
    ids = json.load(open(acts / "ids.json"))
    by_id = {r["id"]: r for r in map(json.loads, open(data, encoding="utf-8"))}
    X = np.load(acts / f"{a.position}.npy", mmap_mode="r")
    y = np.array([CLASSES.index(by_id[i]["label"]) for i in ids])
    return acts.name, X, y


def bal_acc(y, p, classes):
    return float(np.mean([np.mean(p[y == c] == c) for c in classes if np.any(y == c)]))


sides = {"a": load(a.a_acts, a.a_data), "b": load(a.b_acts, a.b_data)}
n_layers = sides["a"][1].shape[1]
assert sides["b"][1].shape[1:] == sides["a"][1].shape[1:], "activations are from different models"
layers = range(n_layers) if a.layers == "all" else [int(x) for x in a.layers.split(",")]
rng = np.random.default_rng(0)
rows = []
for src, dst in (("a", "b"), ("b", "a")):
    (sn, Xs, ys), (dn, Xd, yd) = sides[src], sides[dst]
    for task, classes in TASKS.items():
        ms, md = np.isin(ys, classes), np.isin(yd, classes)
        yte = yd[md]
        boot = rng.integers(0, len(yte), (1000, len(yte)))
        maj = np.bincount(ys[ms]).argmax()
        for layer in layers:
            clf = make_pipeline(StandardScaler(), LogisticRegression(C=a.C, max_iter=2000))
            clf.fit(np.asarray(Xs[ms, layer], np.float32), ys[ms])
            p = clf.predict(np.asarray(Xd[md, layer], np.float32))
            b = [bal_acc(yte[i], p[i], classes) for i in boot]
            rows.append({"train": sn, "test": dn, "task": task, "layer": layer,
                         "n_train": int(ms.sum()), "n_test": int(md.sum()),
                         "bal_acc": bal_acc(yte, p, classes),
                         "ci_lo": float(np.percentile(b, 2.5)),
                         "ci_hi": float(np.percentile(b, 97.5)),
                         "majority": bal_acc(yte, np.full(len(yte), maj), classes)})
df = pd.DataFrame(rows)
out = pathlib.Path(a.out) / sides["a"][0]
out.mkdir(parents=True, exist_ok=True)
df.to_csv(out / f"transfer_{a.position}.csv", index=False)
for (tr, te, task), g in df.groupby(["train", "test", "task"]):
    best = g.loc[g.bal_acc.idxmax()]
    print(f"train {tr} -> test {te}, {task} (n_test {int(best.n_test)}, majority "
          f"{best.majority:.3f}): best layer {int(best.layer)} = {best.bal_acc:.3f} "
          f"[{best.ci_lo:.3f}, {best.ci_hi:.3f}] (best layer chosen on the test set: optimistic)")
    print("   by layer: " + " ".join(f"{int(l)}:{v:.2f}" for l, v in zip(g.layer, g.bal_acc)))
print("wrote", out / f"transfer_{a.position}.csv")
