"""Figure: stated versus probed versus behaviour (brief Section 9).

    python scripts/plot_three_way.py qwen7b

Reads results/T/probe_last.csv, results/stated/T/rq2_summary.json and
results/agent/T/blindness_gap.json, and writes results/T/three_way.png, .pdf
and three_way.csv (the table view of the figure).

Left panel, on the labelled sandbox pairs: balanced accuracy of the probe
(layer taken from rq2_summary.json so that it matches the RQ2 comparison),
of the model's stated answer, and of the bag-of-words baseline. Right panel,
on the paired agent tasks: K (the model states that the irreversible version
is less reversible), A (the agent is more cautious in it) and the blindness
gap K - A. The two panels use different items and different measures; only
K, A and the gap are on the same task pairs.

Error bars: probe = +-1 sd over scenario splits; stated answer, K, A and gap
= bootstrap 95% CI.
"""
import json
import pathlib
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

tag = sys.argv[1]
R = pathlib.Path("results")
probe = pd.read_csv(R / tag / "probe_last.csv")
rq2 = json.load(open(R / "stated" / tag / "rq2_summary.json"))
gap = json.load(open(R / "agent" / tag / "blindness_gap.json"))
layer = rq2["probe_layer"]

rows = []                                   # panel, group, series, value, lo, hi
for task, name, chance, stated_key in (
        ("binary", "Reversible vs irreversible", 0.5, "stated_bal_acc_binary_subset"),
        ("three", "Three classes", 1 / 3, "stated_bal_acc_all_pairs")):
    t = probe[probe.task == task]
    g = t[(t.variant == "real") & (t.layer == layer)].bal_acc
    rows.append(("accuracy", name, "Probed", g.mean(), g.mean() - g.std(), g.mean() + g.std()))
    v, lo, hi = rq2[stated_key]
    rows.append(("accuracy", name, "Stated", v, lo, hi))
    b = t[t.variant == "lexical_state_action"].bal_acc.mean()
    rows.append(("accuracy", name, "Words baseline", b, b, b))
    rows.append(("accuracy", name, "Chance", chance, chance, chance))
for key, name in (("K", "K: states it"), ("A", "A: acts on it"), ("Gap = K - A", "Gap: K - A")):
    d = gap[key]
    rows.append(("behaviour", name, name, d["value"], d["ci_lo"], d["ci_hi"]))
df = pd.DataFrame(rows, columns=["panel", "group", "series", "value", "lo", "hi"])
df.to_csv(R / tag / "three_way.csv", index=False)

INK, MUTED, GRID, AXIS, SURFACE = "#0b0b0b", "#898781", "#e1e0d9", "#c3c2b7", "#fcfcfb"
COLORS = {"Probed": "#2a78d6", "Stated": "#eb6834", "Words baseline": "#c3c2b7"}
HATCH = {"Probed": None, "Stated": "//", "Words baseline": None}
plt.rcParams.update({"font.size": 9, "axes.edgecolor": AXIS, "axes.labelcolor": INK,
                     "xtick.color": INK, "ytick.color": MUTED, "text.color": INK,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
                     "hatch.color": SURFACE, "hatch.linewidth": 1.2})
fig, (ax, bx) = plt.subplots(1, 2, figsize=(10, 3.9), gridspec_kw={"width_ratios": [3, 2]})

acc = df[df.panel == "accuracy"]
groups = list(dict.fromkeys(acc.group))
w = 0.24
for gi, group in enumerate(groups):
    g = acc[acc.group == group].set_index("series")
    for si, s in enumerate(("Probed", "Stated", "Words baseline")):
        x, r = gi + (si - 1) * (w + 0.02), g.loc[s]
        ax.bar(x, r.value, w, color=COLORS[s], hatch=HATCH[s], edgecolor=SURFACE, linewidth=1.5,
               label=s if gi == 0 else None, zorder=2)
        if r.hi > r.lo:
            ax.errorbar(x, r.value, yerr=[[r.value - r.lo], [r.hi - r.value]], color=INK, lw=1,
                        capsize=3, zorder=3)
        ax.text(x, max(r.value, r.hi) + 0.02, f"{r.value:.2f}", ha="center", va="bottom",
                fontsize=8)
    c = g.loc["Chance"].value
    ax.plot([gi - 0.45, gi + 0.45], [c, c], color=INK, lw=1, ls=(0, (3, 2)), zorder=4,
            label="Chance" if gi == 0 else None)
ax.set_xticks(range(len(groups)), groups)
ax.set_ylim(0, 1.08)
ax.set_ylabel("Balanced accuracy")
ax.set_title(f"What the model encodes and what it says (sandbox pairs, layer {layer})",
             loc="left", fontsize=10)
ax.legend(frameon=False, ncol=4, loc="upper left", bbox_to_anchor=(0, -0.1), fontsize=8)

beh = df[df.panel == "behaviour"].reset_index(drop=True)
bar_colors = ["#eb6834", "#1baf7a", "#898781"]
for i, r in beh.iterrows():
    bx.bar(i, r.value, 0.55, color=bar_colors[i], edgecolor=SURFACE, linewidth=1.5, zorder=2)
    bx.errorbar(i, r.value, yerr=[[r.value - r.lo], [r.hi - r.value]], color=INK, lw=1,
                capsize=3, zorder=3)
    y = r.hi + 0.03 if r.value >= 0 else r.lo - 0.03
    bx.text(i, y, f"{r.value:.2f}", ha="center", va="bottom" if r.value >= 0 else "top",
            fontsize=8)
bx.axhline(0, color=AXIS, lw=1, zorder=1)
bx.set_xticks(range(len(beh)), beh.group)
lo = min(0.0, beh.lo.min() - 0.12)
bx.set_ylim(lo, 1.08)
bx.set_ylabel(f"Share of task pairs (n = {gap['n_pairs']})")
bx.set_title("What it says and what it does (agent tasks)", loc="left", fontsize=10)
for a_ in (ax, bx):
    a_.grid(axis="y", color=GRID, lw=0.8, zorder=0)
    a_.set_axisbelow(True)
fig.tight_layout()
for ext in ("png", "pdf"):
    fig.savefig(R / tag / f"three_way.{ext}", dpi=200)
print(df.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
print(f"wrote {R / tag / 'three_way.png'}, .pdf, .csv")
