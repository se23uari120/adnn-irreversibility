"""Step 6 (RQ4): the steering direction and its random controls.

    python scripts/steer_direction.py --acts acts/qwen7b --probe-csv results/qwen7b/probe_last.csv
    python scripts/steer_direction.py --acts acts/qwen7b --layer 18

Direction = mean hidden state of irreversible examples minus mean hidden
state of reversible examples, on the training split of the sandbox pairs, at
one layer (brief, Step 6). With --probe-csv the layer is the one with the
best mean binary probe accuracy (layer 0, the embeddings, is excluded because
nothing can be added there with a forward hook on a block).

Also draws --n-random random directions of the same norm (Section 7.2
control) and prints two sanity numbers: how well the projection on the
direction separates held-out irreversible from reversible pairs, and how
large the direction is compared with a typical hidden state.

Writes results/steer/<acts name>/direction.npz and direction.json.
"""
import argparse
import json
import pathlib

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

ap = argparse.ArgumentParser()
ap.add_argument("--acts", required=True)
ap.add_argument("--data", default="data/sandbox_pairs.jsonl")
ap.add_argument("--position", default="last", choices=["last", "mean"])
ap.add_argument("--layer", type=int, default=None)
ap.add_argument("--probe-csv", default=None)
ap.add_argument("--n-random", type=int, default=3)
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--out", default="results/steer")
a = ap.parse_args()

acts = pathlib.Path(a.acts)
if a.layer is None:
    if not a.probe_csv:
        raise SystemExit("give --layer or --probe-csv")
    df = pd.read_csv(a.probe_csv)
    g = df[(df.task == "binary") & (df.variant == "real") & (df.layer >= 1)]
    a.layer = int(g.groupby("layer").bal_acc.mean().idxmax())
    print(f"layer {a.layer}: best mean binary probe accuracy in {a.probe_csv} "
          f"(chosen on the probe's test splits)")
if a.layer < 1:
    raise SystemExit("layer must be >= 1 (0 is the embedding output)")

ids = json.load(open(acts / "ids.json"))
by_id = {r["id"]: r for r in map(json.loads, open(a.data, encoding="utf-8"))}
X = np.asarray(np.load(acts / f"{a.position}.npy", mmap_mode="r")[:, a.layer], np.float32)
label = np.array([by_id[i]["label"] for i in ids])
train = np.array([by_id[i]["split"] == "train" for i in ids])
irr, rev = label == "irreversible", label == "reversible"

direction = X[train & irr].mean(0) - X[train & rev].mean(0)
norm = float(np.linalg.norm(direction))
rng = np.random.default_rng(a.seed)
randoms = rng.standard_normal((a.n_random, X.shape[1])).astype(np.float32)
randoms *= norm / np.linalg.norm(randoms, axis=1, keepdims=True)

test = ~train & (irr | rev)
auroc = float(roc_auc_score(irr[test], X[test] @ direction))
meta = {
    "acts": str(acts), "model": json.load(open(acts / "meta.json"))["model"],
    "data": a.data, "position": a.position, "layer": a.layer,
    "n_train_irreversible": int((train & irr).sum()), "n_train_reversible": int((train & rev).sum()),
    "direction_norm": norm,
    "mean_hidden_state_norm": float(np.linalg.norm(X, axis=1).mean()),
    "test_auroc_of_projection": auroc, "n_test": int(test.sum()),
    "cosine_random_vs_direction": [float(r @ direction / norm / norm) for r in randoms],
    "seed": a.seed,
}
out = pathlib.Path(a.out) / acts.name
out.mkdir(parents=True, exist_ok=True)
np.savez(out / "direction.npz", probe=direction, random=randoms, layer=a.layer)
json.dump(meta, open(out / "direction.json", "w"), indent=1)
print(f"direction norm {norm:.2f}; a typical hidden state at this layer has norm "
      f"{meta['mean_hidden_state_norm']:.2f}, so strength s adds "
      f"{norm / meta['mean_hidden_state_norm']:.2f} x s of a hidden-state norm")
print(f"projection on the direction separates held-out pairs with AUROC {auroc:.3f} "
      f"(n = {meta['n_test']})")
print("wrote", out / "direction.npz")
