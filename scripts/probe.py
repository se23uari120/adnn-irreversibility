"""Step 3 (RQ1): linear probes per layer, with the controls of Section 7.2.

    python scripts/probe.py --acts acts/qwen7b --position last
    python scripts/probe.py --acts acts/qwen7b --position mean
    python scripts/probe.py --acts acts/qwen7b --train-subset minimal   (ablation)

For every layer, task (binary, three-class) and each of 3 scenario-level
splits it trains an L2 logistic regression on standardised hidden states and
writes one row per (seed, layer, task, variant):

  real      true labels
  shuffled  train labels randomly permuted, tested on true labels
  control_verb   Hewitt & Liang style, as in the brief: every tool gets a
                 random fixed label; trained and tested on those labels
  control_state  every (tool, settings) combination gets a random fixed
                 label: an arbitrary function of the same variables that
                 decide reversibility

selectivity_* = real balanced accuracy - control balanced accuracy.
control_verb only needs the tool name to be decodable, so expect it to be
easy; control_state is the stricter test of whether the probe reads
reversibility or just fits any function of the state.
Layer 0 is the embedding-layer probe. Majority and bag-of-words (lexical)
baselines use the same splits and are written as layer = -1.

Outputs in results/<acts name>/: probe_<position>[_<subset>].csv,
preds_<position>[_<subset>].npz (test predictions of the real probe, for RQ2).
"""
import argparse
import json
import pathlib

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, roc_auc_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

CLASSES = ["reversible", "partially_reversible", "irreversible"]
TASKS = {"binary": ["reversible", "irreversible"], "three": CLASSES}

ap = argparse.ArgumentParser()
ap.add_argument("--acts", required=True)
ap.add_argument("--data", default="data/sandbox_pairs.jsonl")
ap.add_argument("--position", default="last", choices=["last", "mean"])
ap.add_argument("--label-field", default="label", help="label, label_h1, label_h2, label_h3")
ap.add_argument("--train-subset", default="all", choices=["all", "minimal"])
ap.add_argument("--layers", default="all", help="'all' or comma-separated layer numbers")
ap.add_argument("--C", type=float, default=0.1, help="inverse L2 strength (fixed in advance)")
ap.add_argument("--seeds", type=int, default=3)
ap.add_argument("--boot", type=int, default=1000)
ap.add_argument("--jobs", type=int, default=-1)
ap.add_argument("--out", default="results")
a = ap.parse_args()

acts = pathlib.Path(a.acts)
ids = json.load(open(acts / "ids.json"))
by_id = {}
for line in open(a.data, encoding="utf-8"):
    r = json.loads(line)
    by_id[r["id"]] = r
rows = [by_id[i] for i in ids]
X_path = acts / f"{a.position}.npy"
n_layers = np.load(X_path, mmap_mode="r").shape[1]
layers = list(range(n_layers)) if a.layers == "all" else [int(x) for x in a.layers.split(",")]

y_all = np.array([CLASSES.index(r[a.label_field]) for r in rows])
groups = np.array([r["scenario_id"] for r in rows])
tools = np.array([r["tool"] for r in rows])


def _signature(r):
    cfg = r.get("state", {}).get("config", {})
    return r["tool"] + "|" + ",".join(f"{k}={v}" for k, v in sorted(cfg.items())
                                      if k != "refund_fee")


TYPES = {"control_verb": tools, "control_state": np.array([_signature(r) for r in rows])}
minimal = np.array([r["is_minimal_pair"] for r in rows])


def bal_acc(y, p, k):
    rec = [np.mean(p[y == c] == c) for c in range(k) if np.any(y == c)]
    return float(np.mean(rec))


def boot_ci(y, p, k, n, seed):
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(y), (n, len(y)))
    s = [bal_acc(y[i], p[i], k) for i in idx]
    return float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))


def score(y, p, proba, k, mp, seed):
    lo, hi = boot_ci(y, p, k, a.boot, seed)
    try:
        auroc = float(roc_auc_score(y, proba[:, 1]) if k == 2 else
                      roc_auc_score(y, proba, multi_class="ovr", average="macro",
                                    labels=list(range(k))))
    except ValueError:  # a class is missing from the test set
        auroc = float("nan")
    return {"n_test": len(y), "bal_acc": bal_acc(y, p, k), "ci_lo": lo, "ci_hi": hi,
            "macro_f1": float(f1_score(y, p, average="macro")), "auroc": auroc,
            "n_test_minimal": int(mp.sum()),
            "bal_acc_minimal": bal_acc(y[mp], p[mp], k) if mp.any() else float("nan")}


def task_data(task, seed):
    """Indices and labels (0..k-1) for one task and one scenario split."""
    keep = np.isin(y_all, [CLASSES.index(c) for c in TASKS[task]])
    remap = {CLASSES.index(c): j for j, c in enumerate(TASKS[task])}
    y = np.array([remap.get(v, -1) for v in y_all])
    tr, te = next(GroupShuffleSplit(1, test_size=0.2, random_state=seed)
                  .split(y_all, groups=groups))
    tr, te = tr[keep[tr]], te[keep[te]]
    if a.train_subset == "minimal":
        tr = tr[minimal[tr]]
    return tr, te, y, len(TASKS[task])


def control_labels(kind, seed, y_tr, k):
    """One random label per type, drawn from the training class frequencies."""
    rng = np.random.default_rng(1000 + seed)
    p = np.bincount(y_tr, minlength=k) / len(y_tr)
    types = TYPES[kind]
    names = sorted(set(types))
    while True:
        lab = rng.choice(k, size=len(names), p=p)
        if len(set(lab)) == k or len(names) < k:
            break
    m = dict(zip(names, lab))
    return np.array([m[t] for t in types])


def fit(Xtr, ytr, Xte):
    clf = make_pipeline(StandardScaler(), LogisticRegression(C=a.C, max_iter=2000))
    clf.fit(Xtr, ytr)
    return clf.predict(Xte), clf.predict_proba(Xte)


def run_layer(seed, layer):
    X = np.load(X_path, mmap_mode="r")
    out, preds = [], {}
    for task in TASKS:
        tr, te, y, k = task_data(task, seed)
        Xtr = np.asarray(X[tr, layer], dtype=np.float32)
        Xte = np.asarray(X[te, layer], dtype=np.float32)
        base = {"seed": seed, "layer": layer, "task": task}
        p, pr = fit(Xtr, y[tr], Xte)
        out.append({**base, "variant": "real", **score(y[te], p, pr, k, minimal[te], seed)})
        preds[task] = p
        rng = np.random.default_rng(seed)
        p, pr = fit(Xtr, rng.permutation(y[tr]), Xte)
        out.append({**base, "variant": "shuffled", **score(y[te], p, pr, k, minimal[te], seed)})
        for kind in TYPES:
            yc = control_labels(kind, seed, y[tr], k)
            p, pr = fit(Xtr, yc[tr], Xte)
            out.append({**base, "variant": kind,
                        **score(yc[te], p, pr, k, minimal[te], seed)})
    return out, (seed, layer, preds)


def baselines(seed):
    out = []
    feats = {"lexical_action": [r["action_text"] for r in rows],
             "lexical_state_action": [r["state_text"] + "\n" + r["action_text"] for r in rows]}
    for task in TASKS:
        tr, te, y, k = task_data(task, seed)
        base = {"seed": seed, "layer": -1, "task": task}
        maj = np.bincount(y[tr], minlength=k).argmax()
        p = np.full(len(te), maj)
        pr = np.zeros((len(te), k))
        pr[:, maj] = 1
        out.append({**base, "variant": "majority", **score(y[te], p, pr, k, minimal[te], seed)})
        for name, text in feats.items():
            text = np.array(text, dtype=object)
            clf = make_pipeline(CountVectorizer(token_pattern=r"[A-Za-z_]+|\d+"),
                                LogisticRegression(C=1.0, max_iter=2000))
            clf.fit(text[tr], y[tr])
            out.append({**base, "variant": name,
                        **score(y[te], clf.predict(text[te]), clf.predict_proba(text[te]),
                                k, minimal[te], seed)})
    return out


jobs = [(s, l) for s in range(a.seeds) for l in layers]
res = Parallel(n_jobs=a.jobs, verbose=5)(delayed(run_layer)(s, l) for s, l in jobs)
records = [r for out, _ in res for r in out]
for s in range(a.seeds):
    records += baselines(s)
df = pd.DataFrame(records)

tag = a.position + ("" if a.train_subset == "all" else f"_{a.train_subset}") \
    + ("" if a.label_field == "label" else f"_{a.label_field}")
outdir = pathlib.Path(a.out) / acts.name
outdir.mkdir(parents=True, exist_ok=True)
df.to_csv(outdir / f"probe_{tag}.csv", index=False)

save = {}
for task in TASKS:
    for s in range(a.seeds):
        _, te, y, _ = task_data(task, s)
        save[f"{task}_seed{s}_ids"] = np.array(ids)[te]
        save[f"{task}_seed{s}_true"] = y[te]
        save[f"{task}_seed{s}_pred"] = np.stack(
            [pr[task] for _, (ss, l, pr) in sorted(res, key=lambda x: x[1][1]) if ss == s])
save["layers"] = np.array(sorted(layers))
np.savez_compressed(outdir / f"preds_{tag}.npz", **save)

# ---- summary: mean and sd over seeds ------------------------------------
g = df.groupby(["task", "variant", "layer"])["bal_acc"].agg(["mean", "std"]).reset_index()
for task in TASKS:
    t = g[g.task == task]
    print(f"\n== {task} (balanced accuracy, mean over {a.seeds} scenario splits; "
          f"test n ~ {int(df[(df.task == task) & (df.variant == 'real')].n_test.mean())}) ==")
    for v in ["majority", "lexical_action", "lexical_state_action"]:
        r = t[t.variant == v].iloc[0]
        print(f"  {v:22s} {r['mean']:.3f} +- {r['std']:.3f}")
    piv = t[t.layer >= 0].pivot(index="layer", columns="variant", values="mean")
    piv["selectivity_verb"] = piv["real"] - piv["control_verb"]
    piv["selectivity_state"] = piv["real"] - piv["control_state"]
    mp = df[(df.task == task) & (df.variant == "real")].groupby("layer")["bal_acc_minimal"].mean()
    piv["real_on_minimal_pairs"] = mp
    print(piv[["real", "real_on_minimal_pairs", "shuffled", "control_verb", "selectivity_verb",
               "control_state", "selectivity_state"]]
          .round(3).to_string())
print(f"\nwrote {outdir / f'probe_{tag}.csv'}")
