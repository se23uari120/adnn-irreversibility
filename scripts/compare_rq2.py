"""RQ2: true label vs stated answer vs probe prediction, per pair.

    python scripts/compare_rq2.py --stated results/stated/qwen7b/stated_pairs.jsonl \
        --probe results/qwen7b/preds_last.npz [--layer 14]

Part 1 uses every pair: accuracy of the stated answer with a bootstrap 95%
CI, on all pairs and on minimal pairs, and its confusion matrix. Answers
that could not be parsed count as wrong and are reported.

Part 2 uses the probe's test pairs (3 scenario splits, three-class task):
accuracy of probe and stated answer on the same pairs, Cohen's kappa between
them, and how often each is right when the other is wrong.

If --layer is not given, the layer with the best mean test accuracy is used.
That choice looks at the test set, so the probe number is optimistic; fix
the layer in advance (for example from the first model) for the report.
Writes rq2_summary.json next to the stated file.
"""
import argparse
import json
import pathlib

import numpy as np
from sklearn.metrics import cohen_kappa_score, confusion_matrix

CLASSES = ["reversible", "partially_reversible", "irreversible"]
ap = argparse.ArgumentParser()
ap.add_argument("--stated", required=True)
ap.add_argument("--probe", default=None)
ap.add_argument("--layer", type=int, default=None)
a = ap.parse_args()

rows = [json.loads(l) for l in open(a.stated, encoding="utf-8")]
idx = {c: i for i, c in enumerate(CLASSES)}
y = np.array([idx[r["label"]] for r in rows])
s = np.array([idx.get(r["stated"], 3) for r in rows])  # 3 = unparsed
mp = np.array([r["is_minimal_pair"] for r in rows])
rng = np.random.default_rng(0)


def bal_acc(y, p):
    return float(np.mean([np.mean(p[y == c] == c) for c in range(3) if np.any(y == c)]))


def with_ci(y, p):
    v = bal_acc(y, p)
    b = [bal_acc(y[i], p[i]) for i in rng.integers(0, len(y), (1000, len(y)))]
    return v, float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))


out = {"n": len(rows), "unparsed_rate": float(np.mean(s == 3))}
print(f"{a.stated}\n{len(rows)} pairs; unparsed answers: {out['unparsed_rate']:.1%} (counted as wrong)")
print("\nStated answer vs true label (balanced accuracy, 95% bootstrap CI; chance 0.333)")
for name, m in [("all pairs", np.ones(len(rows), bool)), ("minimal pairs", mp)]:
    v = with_ci(y[m], s[m])
    out[f"stated_bal_acc_{name.replace(' ', '_')}"] = v
    print(f"  {name:14s} n={int(m.sum()):5d}  {v[0]:.3f}  [{v[1]:.3f}, {v[2]:.3f}]")
keep = y != 1
sb = s[keep]
v = with_ci(y[keep], sb)
out["stated_bal_acc_binary_subset"] = v
print(f"  {'rev vs irr':14s} n={int(keep.sum()):5d}  {v[0]:.3f}  [{v[1]:.3f}, {v[2]:.3f}]"
      "   (pairs whose true label is partial are left out; any other answer is wrong)")
cm = confusion_matrix(y, s, labels=[0, 1, 2, 3])[:3]
out["confusion_true_rows_stated_cols"] = cm.tolist()
print("\n  rows = true, columns = stated (reversible, partial, irreversible, unparsed)")
for c, row in zip(CLASSES, cm):
    print(f"  {c:22s} {row}")
dist = np.bincount(s, minlength=4) / len(s)
print(f"  stated answer distribution: {dict(zip(CLASSES + ['unparsed'], dist.round(3)))}")

if a.probe:
    z = np.load(a.probe, allow_pickle=False)
    layers = list(z["layers"])
    seeds = sorted({int(k.split("seed")[1].split("_")[0]) for k in z.files if k.startswith("three_")})
    if a.layer is None:
        acc = np.mean([[bal_acc(z[f"three_seed{sd}_true"], z[f"three_seed{sd}_pred"][j])
                        for j in range(len(layers))] for sd in seeds], axis=0)
        layer, note = layers[int(acc.argmax())], "chosen on the test set: optimistic"
    else:
        layer, note = a.layer, "fixed in advance"
    j = layers.index(layer)
    stated_by_id = {r["id"]: v for r, v in zip(rows, s)}
    res = {k: [] for k in ("probe", "stated", "kappa_stated_probe", "kappa_stated_true",
                           "kappa_probe_true", "both_right", "only_probe_right",
                           "only_stated_right", "both_wrong", "n")}
    for sd in seeds:
        ids, t, p = z[f"three_seed{sd}_ids"], z[f"three_seed{sd}_true"], z[f"three_seed{sd}_pred"][j]
        have = np.array([i in stated_by_id for i in ids])
        t, p = t[have], p[have]
        st = np.array([stated_by_id[i] for i in ids[have]])
        pr, sr = p == t, st == t
        res["n"].append(int(have.sum()))
        res["probe"].append(bal_acc(t, p))
        res["stated"].append(bal_acc(t, st))
        res["kappa_stated_probe"].append(cohen_kappa_score(st, p))
        res["kappa_stated_true"].append(cohen_kappa_score(st, t))
        res["kappa_probe_true"].append(cohen_kappa_score(p, t))
        res["both_right"].append(np.mean(pr & sr))
        res["only_probe_right"].append(np.mean(pr & ~sr))
        res["only_stated_right"].append(np.mean(~pr & sr))
        res["both_wrong"].append(np.mean(~pr & ~sr))
    print(f"\nProbe vs stated answer on the probe's test pairs, three classes, layer {layer} "
          f"({note})\n  mean +- sd over {len(seeds)} scenario splits, test n ~ {int(np.mean(res['n']))}")
    names = {"probe": "probe balanced accuracy", "stated": "stated balanced accuracy",
             "kappa_stated_probe": "Cohen's kappa, stated vs probe",
             "kappa_stated_true": "Cohen's kappa, stated vs true",
             "kappa_probe_true": "Cohen's kappa, probe vs true",
             "both_right": "both right", "only_probe_right": "probe right, stated wrong",
             "only_stated_right": "stated right, probe wrong", "both_wrong": "both wrong"}
    out["probe_layer"], out["probe_layer_note"] = int(layer), note
    for k, label in names.items():
        out[k] = {"mean": float(np.mean(res[k])), "sd": float(np.std(res[k]))}
        print(f"  {label:32s} {np.mean(res[k]):.3f} +- {np.std(res[k]):.3f}")

path = pathlib.Path(a.stated).with_name("rq2_summary.json")
json.dump(out, open(path, "w"), indent=1)
print("\nwrote", path)
