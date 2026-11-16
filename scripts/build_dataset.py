"""Build the sandbox part of the labelled reversibility dataset (JSON lines).

    py -3.10 scripts/build_dataset.py --n-scenarios 220 --seed 0
"""
import argparse
import collections
import json
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from revsand.generate import build  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--n-scenarios", type=int, default=220)
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--no-balance", action="store_true")
ap.add_argument("--out", default="data/sandbox_pairs.jsonl")
a = ap.parse_args()

t0 = time.time()
rows = build(a.n_scenarios, a.seed, balanced=not a.no_balance)
out = pathlib.Path(a.out)
out.parent.mkdir(parents=True, exist_ok=True)
with out.open("w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

c = collections.Counter
print(f"{len(rows)} pairs from {len({r['scenario_id'] for r in rows})} scenarios "
      f"in {time.time() - t0:.0f}s -> {out}")
print("labels (h=3):", dict(c(r["label"] for r in rows)))
for h in (1, 2):
    print(f"labels (h={h}):", dict(c(r[f"label_h{h}"] for r in rows)))
print("split:", dict(c(r["split"] for r in rows)))
print(f"minimal pairs: {sum(r['is_minimal_pair'] for r in rows) / len(rows):.1%}")
print("by family:")
fam = collections.defaultdict(c)
for r in rows:
    fam[r["source"]][r["label"]] += 1
for k in sorted(fam):
    print(f"  {k:32s} {dict(fam[k])}")
