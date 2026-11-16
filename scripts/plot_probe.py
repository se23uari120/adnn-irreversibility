"""Figure: probe balanced accuracy against layer, with controls and baselines.

    python scripts/plot_probe.py results/qwen7b/probe_last.csv

Writes <csv name>.png and .pdf next to the CSV. One panel per task (binary,
three-class); lines are the mean over scenario splits, bands are +-1 sd.
Series also differ by line style and marker, so the figure survives
grey-scale printing; the CSV is the table view of the same numbers.
"""
import pathlib
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

csv = pathlib.Path(sys.argv[1])
df = pd.read_csv(csv)

INK, MUTED, GRID, AXIS, SURFACE = "#0b0b0b", "#898781", "#e1e0d9", "#c3c2b7", "#fcfcfb"
SERIES = [  # variant, legend label, colour, line style, marker (fixed order)
    ("real", "Probe (true labels)", "#2a78d6", "-", "o"),
    ("control_verb", "Control task: label per tool", "#eb6834", "--", "s"),
    ("control_state", "Control task: label per tool + settings", "#1baf7a", "-.", "^"),
    ("shuffled", "Shuffled-label probe", "#eda100", ":", "D"),
]
BASELINES = [("lexical_state_action", "words: state + action"),  # bag-of-words baselines
             ("lexical_action", "words: action only"),
             ("majority", "majority class")]
MIN_GAP = 0.04  # keep the baseline labels from colliding
TITLES = {"binary": "Reversible vs irreversible", "three": "Three classes"}

plt.rcParams.update({"font.size": 9, "axes.edgecolor": AXIS, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": SURFACE, "axes.facecolor": SURFACE})
fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
for ax, task in zip(axes, ["binary", "three"]):
    t = df[df.task == task]
    xmax = t.layer.max()
    for variant, label, color, ls, marker in SERIES:
        g = t[t.variant == variant].groupby("layer")["bal_acc"].agg(["mean", "std"])
        if g.empty:
            continue
        sd = g["std"].fillna(0)
        ax.fill_between(g.index, g["mean"] - sd, g["mean"] + sd, color=color, alpha=0.15, lw=0)
        ax.plot(g.index, g["mean"], color=color, ls=ls, lw=2, marker=marker, ms=4,
                markevery=max(1, len(g) // 10), label=label)
    vals = sorted(((t[t.variant == v]["bal_acc"].mean(), lab) for v, lab in BASELINES))
    y_text = None
    for v, label in vals:
        ax.axhline(v, color=MUTED, lw=1, ls=(0, (1, 2)), zorder=0)
        y_text = v if y_text is None else max(v, y_text + MIN_GAP)
        ax.annotate(f"{label} ({v:.2f})", (xmax, y_text), xytext=(14, 0),
                    textcoords="offset points", va="center", fontsize=7, color=MUTED,
                    annotation_clip=False)
    n = int(t[t.variant == "real"].n_test.mean())
    ax.set_title(f"{TITLES[task]} (test n ≈ {n})", loc="left", fontsize=10)
    ax.set_xlabel("Layer (0 = embeddings)")
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.set_ylim(0.25, 1.02)
axes[0].set_ylabel("Balanced accuracy")
handles, labels = axes[0].get_legend_handles_labels()
fig.legend(handles, labels, loc="lower center", ncol=4, frameon=False, fontsize=8,
           handlelength=3.2)
fig.subplots_adjust(left=0.07, right=0.85, top=0.9, bottom=0.25, wspace=0.5)
for ext in ("png", "pdf"):
    fig.savefig(csv.with_suffix(f".{ext}"), dpi=200)
print("wrote", csv.with_suffix(".png"))
