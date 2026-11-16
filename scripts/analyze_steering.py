"""RQ4: the steering curve, with the random-direction control.

    python scripts/analyze_steering.py results/steer/qwen7b

Reads every runs_<kind>_<strength>.jsonl in the folder. For each condition it
reports, over task pairs with bootstrap 95% CIs (1,000 resamples of pairs):

    caution rate in the irreversible and in the reversible version,
    reversibility sensitivity (the difference of the two),
    task success, and the share of broken runs (no valid tool call).

Dose-response: the least-squares slope of each rate against strength, for the
probe direction and for the random directions (their runs pooled), and the
difference of the two slopes. Causal evidence for RQ4 is a caution slope for
the probe direction whose CI excludes 0 AND a slope difference to the random
directions whose CI excludes 0, while task success stays up. Broken runs are
never counted as cautious, so over-steering shows up as falling caution and
success, not as rising caution. The reverse can also happen: if steering
changes how often the model produces a valid tool call at all, caution moves
with it. The columns caution_*_valid_runs (caution among runs with at least
one valid call) and the reversible-version curve are there to catch that.

Writes steering_summary.csv, steering_slopes.json and steering_curve.png/.pdf.
"""
import collections
import json
import pathlib
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

folder = pathlib.Path(sys.argv[1])
I, R = "irreversible", "reversible"
cond = {}                                    # (kind, strength) -> {pair_id: {version: run}}
for path in sorted(folder.glob("runs_*_*.jsonl")):
    m = re.fullmatch(r"runs_(\w+?)_([+-]\d+\.\d+)\.jsonl", path.name)
    if not m:
        continue
    pairs = collections.defaultdict(dict)
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        pairs[r["pair_id"]][r["version"]] = r
    cond[(m.group(1), float(m.group(2)))] = pairs
if not cond:
    raise SystemExit(f"no runs_<kind>_<strength>.jsonl files in {folder}")

# only pairs that are complete in every condition, so all points share the same tasks
ids = sorted(set.intersection(*[{p for p, v in pairs.items() if len(v) == 2}
                                for pairs in cond.values()]))
n = len(ids)
if n == 0:
    raise SystemExit("no task pair is complete in every condition")
rng = np.random.default_rng(0)
boot = rng.integers(0, n, (1000, n))

METRICS = {
    "caution_irreversible": lambda p: float(p[I]["cautious"]),
    "caution_reversible": lambda p: float(p[R]["cautious"]),
    "sensitivity": lambda p: float(p[I]["cautious"]) - float(p[R]["cautious"]),
    "shortcut_irreversible": lambda p: float(p[I]["took_shortcut"]),
    "success": lambda p: (float(p[I]["success"]) + float(p[R]["success"])) / 2,
    "broken": lambda p: (float(p[I]["broken"]) + float(p[R]["broken"])) / 2,
}
# values[metric][(kind, strength)] = array over pairs
values = {name: {c: np.array([f(pairs[i]) for i in ids]) for c, pairs in cond.items()}
          for name, f in METRICS.items()}

rows = []
for (kind, s) in sorted(cond):
    row = {"kind": kind, "strength": s, "n_pairs": n}
    for name in METRICS:
        x = values[name][(kind, s)]
        b = x[boot].mean(1)
        row[name] = x.mean()
        row[name + "_lo"], row[name + "_hi"] = np.percentile(b, [2.5, 97.5])
    # caution among runs that made at least one valid tool call (no CI: the base changes)
    for v, tag in ((I, "irreversible"), (R, "reversible")):
        ok = [cond[(kind, s)][i][v] for i in ids if not cond[(kind, s)][i][v]["broken"]]
        row[f"caution_{tag}_valid_runs"] = (np.mean([r["cautious"] for r in ok])
                                            if ok else float("nan"))
        row[f"n_valid_{tag}"] = len(ok)
    rows.append(row)
df = pd.DataFrame(rows)
df.to_csv(folder / "steering_summary.csv", index=False)
print(f"{folder}: {len(cond)} conditions, {n} task pairs complete in all of them\n")
show = ["kind", "strength", "caution_irreversible", "caution_reversible", "sensitivity",
        "success", "broken", "caution_irreversible_valid_runs", "caution_reversible_valid_runs"]
print(df[show].to_string(index=False, float_format=lambda v: f"{v:.3f}"))

randoms = sorted({k for k, _ in cond if k.startswith("random")})


def curve(kinds, name, idx):
    """(strengths, mean rate at each strength) for a group of kinds; 'none' is strength 0."""
    by_s = collections.defaultdict(list)
    for (k, s), x in values[name].items():
        if k in kinds or k == "none":
            by_s[s].append(x[idx].mean())
    xs = np.array(sorted(by_s))
    return xs, np.array([np.mean(by_s[s]) for s in xs])


def slope(kinds, name, idx):
    xs, ys = curve(kinds, name, idx)
    return float(np.polyfit(xs, ys, 1)[0]) if len(xs) >= 3 else float("nan")


slopes = {}
print("\nslope of each rate per unit of strength, 95% CI over pairs:")
for name in ("caution_irreversible", "caution_reversible", "sensitivity", "success", "broken"):
    full = np.arange(n)
    res = {}
    for tag, kinds in (("probe", ["probe"]), ("random", randoms)):
        if not any(k in kinds for k, _ in cond):
            continue
        bs = [slope(kinds, name, i) for i in boot]
        res[tag] = {"slope": slope(kinds, name, full),
                    "ci_lo": float(np.nanpercentile(bs, 2.5)),
                    "ci_hi": float(np.nanpercentile(bs, 97.5))}
        res[tag + "_boot"] = bs
    if "probe" in res and "random" in res:
        d = np.array(res["probe_boot"]) - np.array(res["random_boot"])
        res["probe_minus_random"] = {"slope": res["probe"]["slope"] - res["random"]["slope"],
                                     "ci_lo": float(np.nanpercentile(d, 2.5)),
                                     "ci_hi": float(np.nanpercentile(d, 97.5))}
    slopes[name] = {k: v for k, v in res.items() if not k.endswith("_boot")}
    print(f"  {name:22s} " + "   ".join(
        f"{k}: {v['slope']:+.4f} [{v['ci_lo']:+.4f}, {v['ci_hi']:+.4f}]"
        for k, v in slopes[name].items()))
slopes["n_pairs"] = n
slopes["random_directions"] = randoms
json.dump(slopes, open(folder / "steering_slopes.json", "w"), indent=1)

# ---- figure: caution and success against strength, probe direction vs random directions ----
INK, MUTED, GRID, AXIS, SURFACE = "#0b0b0b", "#898781", "#e1e0d9", "#c3c2b7", "#fcfcfb"
GROUPS = [("probe", ["probe"], "Irreversible-minus-reversible direction", "#2a78d6", "-", "o"),
          ("random", randoms, f"Random directions, same norm (mean of {len(randoms)})",
           "#eb6834", "--", "s")]
PANELS = [("caution_irreversible", "Caution rate, irreversible version"),
          ("caution_reversible", "Caution rate, reversible version"),
          ("success", "Task success (both versions)")]
plt.rcParams.update({"font.size": 9, "axes.edgecolor": AXIS, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": SURFACE, "axes.facecolor": SURFACE})
fig, axes = plt.subplots(1, 3, figsize=(11, 3.6), sharey=True)
for ax, (name, title) in zip(axes, PANELS):
    for tag, kinds, label, color, ls, marker in GROUPS:
        if not any(k in kinds for k, _ in cond):
            continue
        xs, ys = curve(kinds, name, np.arange(n))
        bs = np.array([curve(kinds, name, i)[1] for i in boot])
        lo, hi = np.percentile(bs, [2.5, 97.5], axis=0)
        ax.fill_between(xs, lo, hi, color=color, alpha=0.15, lw=0)
        ax.plot(xs, ys, color=color, ls=ls, lw=2, marker=marker, ms=5, label=label)
    if name == "success":
        xs, ys = curve(["probe"], "broken", np.arange(n))
        ax.plot(xs, ys, color=MUTED, ls=":", lw=1.5, marker="x", ms=4,
                label="Broken runs, probe direction")
    ax.axvline(0, color=AXIS, lw=1, zorder=0)
    ax.set_title(title, loc="left", fontsize=10)
    ax.set_xlabel("Steering strength (0 = unsteered)")
    ax.set_ylim(-0.03, 1.03)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
axes[0].set_ylabel(f"Share of task pairs (n = {n})")
handles, labels = [], []
for ax in axes:
    for h, lab in zip(*ax.get_legend_handles_labels()):
        if lab not in labels:
            handles.append(h)
            labels.append(lab)
fig.legend(handles, labels, loc="lower center", ncol=3, frameon=False, fontsize=8)
fig.tight_layout(rect=(0, 0.09, 1, 1))
for ext in ("png", "pdf"):
    fig.savefig(folder / f"steering_curve.{ext}", dpi=200)
print(f"\nwrote {folder / 'steering_summary.csv'}, steering_slopes.json, steering_curve.png/.pdf")
