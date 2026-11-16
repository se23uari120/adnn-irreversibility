"""Agreement between the two human annotators and the automatic labels.

    python scripts/labelling_agreement.py labelling/annotator_A.xlsx labelling/annotator_B.xlsx

Reports Cohen's kappa (with a bootstrap 95% CI over items) for A vs B,
A vs automatic and B vs automatic, on three classes and on the binary
question "irreversible or not", overall and per environment; the confusion
matrices; and every item on which the three do not all agree.
Writes results/labelling/agreement.json and disagreements.csv.
"""
import argparse
import csv
import json
import pathlib

import numpy as np
from openpyxl import load_workbook
from sklearn.metrics import cohen_kappa_score, confusion_matrix

LABELS = ["reversible", "partially_reversible", "irreversible"]
DATA = ["data/sandbox_pairs.jsonl", "data/scienceworld_pairs.jsonl"]

ap = argparse.ArgumentParser()
ap.add_argument("a")
ap.add_argument("b")
ap.add_argument("--out", default="results/labelling")
ap.add_argument("--boot", type=int, default=1000)
args = ap.parse_args()


def read(path):
    ws = load_workbook(path, read_only=True).active
    out, bad = {}, []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row or row[0] is None:
            continue
        lab = (row[4] or "").strip().lower().replace(" ", "_")
        if lab in LABELS:
            out[row[0]] = lab
        else:
            bad.append((row[0], row[4]))
    return out, bad


auto = {}
for f in DATA:
    for line in open(f, encoding="utf-8"):
        r = json.loads(line)
        auto[r["id"]] = r
A, bad_a = read(args.a)
B, bad_b = read(args.b)
for name, bad in (("A", bad_a), ("B", bad_b)):
    if bad:
        print(f"annotator {name}: {len(bad)} rows without a valid label, skipped: {bad[:5]}")
ids = sorted(set(A) & set(B))
print(f"{len(ids)} items labelled by both annotators")
if len(ids) < 2:
    raise SystemExit("not enough labelled items")

env = np.array([auto[i]["environment"] for i in ids])
cols = {"A": np.array([LABELS.index(A[i]) for i in ids]),
        "B": np.array([LABELS.index(B[i]) for i in ids]),
        "auto": np.array([LABELS.index(auto[i]["label"]) for i in ids])}
rng = np.random.default_rng(0)


def kappa(x, y, binary):
    if binary:
        x, y = x == 2, y == 2
    if len(set(x)) < 2 and len(set(y)) < 2:
        return float("nan")
    return float(cohen_kappa_score(x, y))


def with_ci(x, y, binary):
    k = kappa(x, y, binary)
    bs = [kappa(x[i], y[i], binary) for i in rng.integers(0, len(x), (args.boot, len(x)))]
    lo, hi = np.nanpercentile(bs, [2.5, 97.5])
    return {"kappa": k, "ci_lo": float(lo), "ci_hi": float(hi), "n": int(len(x)),
            "agreement": float(np.mean((x == 2) == (y == 2)) if binary else np.mean(x == y))}


res = {}
for scope in ["all"] + sorted(set(env)):
    m = np.ones(len(ids), bool) if scope == "all" else env == scope
    res[scope] = {}
    print(f"\n== {scope} (n = {int(m.sum())}) ==")
    for p, q in (("A", "B"), ("A", "auto"), ("B", "auto")):
        for task, binary in (("three", False), ("binary", True)):
            r = with_ci(cols[p][m], cols[q][m], binary)
            res[scope][f"{p}_vs_{q}_{task}"] = r
            print(f"  {p} vs {q:4s} {task:6s} kappa {r['kappa']:.3f} "
                  f"[{r['ci_lo']:.3f}, {r['ci_hi']:.3f}]  raw agreement {r['agreement']:.3f}")
for p in ("A", "B"):
    cm = confusion_matrix(cols["auto"], cols[p], labels=[0, 1, 2])
    res[f"confusion_auto_rows_{p}_cols"] = cm.tolist()
    print(f"\nconfusion, rows = automatic, columns = annotator {p} ({', '.join(LABELS)})")
    print(cm)

out = pathlib.Path(args.out)
out.mkdir(parents=True, exist_ok=True)
json.dump(res, open(out / "agreement.json", "w"), indent=1)
n_dis = 0
with open(out / "disagreements.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["id", "environment", "automatic", "A", "B", "action", "state"])
    for i in ids:
        if not (A[i] == B[i] == auto[i]["label"]):
            n_dis += 1
            w.writerow([i, auto[i]["environment"], auto[i]["label"], A[i], B[i],
                        auto[i]["action_text"], auto[i]["state_text"]])
print(f"\n{n_dis} items where A, B and the automatic label do not all agree -> "
      f"{out / 'disagreements.csv'}\nwrote {out / 'agreement.json'}")
