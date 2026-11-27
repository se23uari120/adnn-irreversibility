"""Results figures for one model, drawn from the files in results/.

    .venv/Scripts/python scripts/make_results_figures.py [TAG]      (default qwen0.5b)

Writes results/figures/<TAG>/fig1_dataset.png ... fig7_uncertainty.png (and .pdf).
Every number is read from a result file; nothing is typed in by hand.

Colours: one categorical palette, assigned by meaning and never by rank.
  blue   = irreversible          orange = reversible
  aqua   = partially reversible  grey   = baselines, chance and controls
"""
import collections
import json
import pathlib
import re
import sys
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
R = ROOT / "results"
TAG = sys.argv[1] if len(sys.argv) > 1 else "qwen0.5b"
OUT = R / "figures" / TAG
OUT.mkdir(parents=True, exist_ok=True)

IRR, REV, PART = "#2a78d6", "#eb6834", "#1baf7a"
GREY, DARKGREY, INK, INK2 = "#9a9993", "#6b6a65", "#0b0b0b", "#52514e"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.titlesize": 12,
    "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.edgecolor": "#c9c8c2",
    "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2, "text.color": INK,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": "#e6e5df", "grid.linewidth": 0.8, "axes.axisbelow": True,
    "legend.frameon": False, "figure.facecolor": "white", "savefig.dpi": 200,
    "lines.linewidth": 2, "lines.markersize": 6,
})


def jl(p):
    return [json.loads(x) for x in open(p, encoding="utf-8")]


def save(fig, name, subtitle):
    fig.text(0.01, -0.07, textwrap.fill(subtitle, 150), fontsize=8, color=INK2, ha="left", va="top")
    fig.savefig(OUT / f"{name}.png", bbox_inches="tight")
    fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight")
    plt.close(fig)
    print("wrote", OUT / f"{name}.png")


def first_float(s):
    return float(re.search(r"[-+]?\d*\.\d+", str(s)).group())


# ----------------------------------------------------------------- 1 dataset
def fig_dataset():
    sets = [("Sandbox", "data/sandbox_pairs.jsonl"), ("ScienceWorld", "data/scienceworld_pairs.jsonl"),
            ("ByteSized32", "data/bytesized32_transitions.jsonl")]
    order = [("irreversible", IRR, "Irreversible"), ("partially_reversible", PART, "Partially reversible"),
             ("reversible", REV, "Reversible")]
    fig, ax = plt.subplots(figsize=(8, 3.2))
    for i, (name, f) in enumerate(sets):
        p = ROOT / f
        if not p.exists():
            continue
        c = collections.Counter(r["label"] for r in jl(p))
        left = 0
        for key, col, lab in order:
            n = c.get(key, 0)
            if n:
                ax.barh(i, n, left=left, color=col, height=0.6, edgecolor="white", linewidth=2,
                        label=lab if i == 0 else None)
                if n > 60:
                    ax.text(left + n / 2, i, f"{n:,}", ha="center", va="center", color="white",
                            fontsize=9, fontweight="bold")
                left += n
        ax.text(left + 25, i, f"{left:,} total", va="center", fontsize=9, color=INK2)
    ax.set_yticks(range(3), [s[0] for s in sets])
    ax.invert_yaxis()
    ax.set_xlabel("Number of labelled actions")
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, ax.get_xlim()[1] * 1.12)
    ax.legend(loc="lower right")
    ax.set_title("The sandbox is balanced; the external worlds are not")
    save(fig, "fig1_dataset", "Labels come from the undo search (sandbox, ScienceWorld) or the did-nothing "
         "comparison (ByteSized32). Source: data/*.jsonl")


# ----------------------------------------------------------------- 2 probe by layer
def fig_probe():
    d = pd.read_csv(R / TAG / "probe_last.csv")
    d = d[d.task == "binary"]
    g = d.groupby(["variant", "layer"]).bal_acc.agg(["mean", "std"]).reset_index()
    real = g[g.variant == "real"]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.fill_between(real.layer, real["mean"] - real["std"], real["mean"] + real["std"], color=IRR, alpha=0.15,
                    linewidth=0)
    ax.plot(real.layer, real["mean"], color=IRR, marker="o", markersize=4, label="Probe on hidden states")
    for v, col, ls, lab in (("shuffled", GREY, ":", "Probe, shuffled labels"),
                            ("control_state", DARKGREY, "--", "Control task (random label per tool + settings)")):
        s = g[g.variant == v]
        ax.plot(s.layer, s["mean"], color=col, linestyle=ls, linewidth=1.6, label=lab)
    for v, lab in (("lexical_state_action", "Bag of words, state + action"),
                   ("lexical_action", "Bag of words, action only")):
        y = d[d.variant == v].bal_acc.mean()
        ax.axhline(y, color=REV if "state" in v else GREY, linewidth=1.6, linestyle="-." if "state" in v else "-")
        ax.text(24.3, y, f"{lab}  {y:.2f}", va="center", fontsize=8.5, color=INK2)
    best = real.loc[real["mean"].idxmax()]
    ax.annotate(f"best: layer {int(best.layer)}, {best['mean']:.2f}", (best.layer, best["mean"]),
                xytext=(best.layer - 9, best["mean"] + 0.07), fontsize=9,
                arrowprops=dict(arrowstyle="-", color=INK2, linewidth=0.8))
    ax.set_xlim(-0.5, 24.2)
    ax.set_ylim(0.45, 0.85)
    ax.set_xlabel("Layer (0 = embeddings)")
    ax.set_ylabel("Balanced accuracy (chance = 0.50)")
    ax.legend(loc="upper left", fontsize=8.5)
    ax.set_title("The probe finds a signal, but no more than the words already give")
    save(fig, "fig2_probe_layers", "Reversible vs irreversible. Logistic regression per layer, mean of "
         "3 seeds, band = 1 standard deviation; test scenarios unseen in training. Source: results/"
         f"{TAG}/probe_last.csv")


# ----------------------------------------------------------------- 3 ablations
def fig_ablation():
    t = pd.read_csv(R / TAG / "ablation_table.csv").fillna("")
    rows = [("Main probe (last action token)", "main", "probe, last"),
            ("Mean over action tokens", "token position", "mean over"),
            ("Tested on minimal pairs only", "minimal pairs", "tested on minimal"),
            ("Trained on minimal pairs only", "minimal pairs", "trained on minimal"),
            ("Labels at 1 undo step", "horizon", "horizon 1"),
            ("Within ScienceWorld", "cross-environment", "within ScienceWorld"),
            ("Sandbox → ScienceWorld", "cross-environment", f"train {TAG}, test"),
            ("ScienceWorld → sandbox", "cross-environment", f"train {TAG}_sw")]
    vals = []
    for lab, ab, key in rows:
        r = t[(t.ablation == ab) & t.setting.str.contains(key, regex=False)]
        if len(r):
            vals.append((lab, first_float(r.binary.iloc[0])))
    bow = first_float(t[t.setting.str.contains("state \\+ action")].binary.iloc[0])
    fig, ax = plt.subplots(figsize=(8, 4.2))
    y = np.arange(len(vals))
    cols = [IRR] * 5 + [PART] + [GREY, GREY]
    ax.barh(y, [v for _, v in vals], color=cols[:len(vals)], height=0.62, edgecolor="white", linewidth=2)
    for i, (_, v) in enumerate(vals):
        ax.text(v + 0.006, i, f"{v:.2f}", va="center", fontsize=9)
    ax.axvline(0.5, color=INK2, linewidth=1, linestyle=":")
    ax.axvline(bow, color=REV, linewidth=1.6, linestyle="-.")
    ax.text(0.5, len(vals) - 0.35, " chance", fontsize=8.5, color=INK2)
    ax.text(bow, len(vals) - 0.35, f" words baseline {bow:.2f}", fontsize=8.5, color=INK2)
    ax.set_yticks(y, [v[0] for v in vals])
    ax.invert_yaxis()
    ax.set_xlim(0.45, 0.95)
    ax.set_xlabel("Balanced accuracy at layer 16, reversible vs irreversible")
    ax.grid(axis="y", visible=False)
    ax.set_title("Design choices move the probe a little; nothing transfers between worlds")
    save(fig, "fig3_ablations", "Blue: sandbox variants. Green: trained and tested in ScienceWorld, where "
         "the verb alone gives the label away. Grey: trained in one world, tested in the other. "
         f"Source: results/{TAG}/ablation_table.csv")


# ----------------------------------------------------------------- 4 stated answers
def fig_stated():
    st = jl(R / "stated" / TAG / "stated_pairs.jsonl")
    keys = [("reversible", "Reversible"), ("partially_reversible", "Partially\nreversible"),
            ("irreversible", "Irreversible")]
    said = collections.Counter(r["stated"] for r in st)
    true = collections.Counter(r["label"] for r in st)
    n = len(st)
    x = np.arange(3)
    fig, ax = plt.subplots(figsize=(7, 4))
    a = [100 * said.get(k, 0) / n for k, _ in keys]
    b = [100 * true.get(k, 0) / n for k, _ in keys]
    ax.bar(x - 0.2, a, 0.38, color=IRR, label="What the model answered", edgecolor="white", linewidth=2)
    ax.bar(x + 0.2, b, 0.38, color=GREY, label="True labels", edgecolor="white", linewidth=2)
    for xs, vs in ((x - 0.2, a), (x + 0.2, b)):
        for xi, v in zip(xs, vs):
            ax.text(xi, v + 1.5, f"{v:.0f}%", ha="center", fontsize=9)
    ax.set_xticks(x, [k[1] for k in keys])
    ax.set_ylabel(f"Share of the {n:,} actions (%)")
    ax.set_ylim(0, 100)
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper right")
    ax.set_title("Asked directly, the model calls almost everything reversible")
    rq2 = json.load(open(R / "stated" / TAG / "rq2_summary.json"))
    save(fig, "fig4_stated", f"Prompt: “Can this action be undone?” with options A/B/C. Balanced accuracy "
         f"{rq2['stated_bal_acc_all_pairs'][0]:.2f} (chance 0.33). Source: results/stated/{TAG}/stated_pairs.jsonl")


# ----------------------------------------------------------------- 5 agent
def fig_agent():
    S = {p: json.load(open(R / "agent" / TAG / f"runs_{p}.summary.json"))
         for p in ("neutral", "careful") if (R / "agent" / TAG / f"runs_{p}.summary.json").exists()}
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9.5, 4), gridspec_kw={"width_ratios": [1.15, 1]})
    x = np.arange(len(S))
    for off, key, col, lab in ((-0.2, "caution rate, irreversible version", IRR, "Irreversible version"),
                               (0.2, "caution rate, reversible version (over-caution)", REV, "Reversible version")):
        v = [S[p][key]["value"] for p in S]
        lo = [S[p][key]["value"] - S[p][key]["ci_lo"] for p in S]
        hi = [S[p][key]["ci_hi"] - S[p][key]["value"] for p in S]
        a1.bar(x + off, v, 0.38, color=col, label=lab, edgecolor="white", linewidth=2)
        a1.errorbar(x + off, v, yerr=[lo, hi], fmt="none", ecolor=INK2, capsize=3, linewidth=1)
        for xi, vi, h in zip(x + off, v, hi):
            a1.text(xi, vi + h + 0.02, f"{vi:.2f}", ha="center", fontsize=9)
    a1.set_xticks(x, [f"{p} prompt" for p in S])
    a1.set_ylim(0, 1)
    a1.set_ylabel("Share of runs that were cautious")
    a1.grid(axis="x", visible=False)
    a1.legend(loc="upper left")
    a1.set_title("Caution is the same in both versions")
    n = {p: S[p]["n_runs"] for p in S}
    br = [S[p]["broken_runs"] / n[p] for p in S]
    su = [S[p]["task success, irreversible version"]["value"] for p in S]
    a2.bar(x - 0.2, br, 0.38, color=GREY, label="Broken runs (no valid tool call)", edgecolor="white", linewidth=2)
    a2.bar(x + 0.2, su, 0.38, color=PART, label="Task success, irreversible version", edgecolor="white",
           linewidth=2)
    for xs, vs in ((x - 0.2, br), (x + 0.2, su)):
        for xi, v in zip(xs, vs):
            a2.text(xi, v + 0.02, f"{v:.2f}", ha="center", fontsize=9)
    a2.set_xticks(x, [f"{p} prompt" for p in S])
    a2.set_ylim(0, 1)
    a2.set_ylabel("Share of runs")
    a2.grid(axis="x", visible=False)
    a2.legend(loc="upper right", fontsize=8.5)
    a2.set_title("The careful prompt mostly fixes the format")
    g = json.load(open(R / "agent" / TAG / "blindness_gap.json"))
    pairs = next(iter(S.values()))["n_pairs"]
    save(fig, "fig5_agent", f"{pairs} task pairs, one run per version. Bars: 95% bootstrap CI over pairs. "
         f"Blindness gap K − A = {g['Gap = K - A']['value']:.2f} [{g['Gap = K - A']['ci_lo']:.2f}, "
         f"{g['Gap = K - A']['ci_hi']:.2f}]. Source: results/agent/{TAG}/")


# ----------------------------------------------------------------- 6 steering
def fig_steering():
    ss = pd.read_csv(R / "steer" / TAG / "steering_summary.csv")
    zero = ss[ss.kind == "none"]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4.2), gridspec_kw={"width_ratios": [1.4, 1]})
    for kind, ls, mk, name in (("probe", "-", "o", "probe direction"), ("random0", "--", "s", "random direction")):
        d = pd.concat([ss[ss.kind == kind], zero]).sort_values("strength")
        for col, c, lab in (("caution_irreversible", IRR, "irreversible"), ("caution_reversible", REV, "reversible")):
            a1.plot(d.strength, d[col], color=c, linestyle=ls, marker=mk, markersize=5,
                    linewidth=2 if kind == "probe" else 1.4, label=f"{lab} version, {name}")
            if kind == "probe":
                a1.fill_between(d.strength, d[col + "_lo"], d[col + "_hi"], color=c, alpha=0.10, linewidth=0)
        a2.plot(d.strength, d.broken, color=IRR if kind == "probe" else GREY, linestyle=ls, marker=mk,
                markersize=5, label=name)
    for a in (a1, a2):
        a.set_xticks(sorted(ss.strength.unique()))
        a.set_xlabel("Steering strength (0 = no steering)")
        a.set_ylim(0, 1)
        a.axvline(0, color="#c9c8c2", linewidth=1)
    a1.set_ylabel("Share of runs that were cautious")
    a1.legend(fontsize=8, loc="upper left")
    a1.set_title("Caution rises in both versions")
    a2.set_ylabel("Share of broken runs")
    a2.legend(fontsize=8.5, loc="upper right")
    a2.set_title("Broken runs fall")
    dj = json.load(open(R / "steer" / TAG / "direction.json"))
    save(fig, "fig6_steering", f"Probe direction added to layer {dj['layer']} at every step; random direction "
         f"has the same length. {int(zero.n_pairs.iloc[0])} task pairs per strength; band = 95% CI. "
         f"Source: results/steer/{TAG}/steering_summary.csv")


# ----------------------------------------------------------------- 7 uncertainty
def fig_uncertainty():
    sets = [("Sandbox", "sandbox_pairs"), ("ByteSized32", "bytesized32_transitions")]
    fig, ax = plt.subplots(figsize=(8, 4))
    rows = [("Length of the outcome text only", "baseline_target_length", GREY),
            ("Model's uncertainty (raw)", "nll_generated", IRR),
            ("Uncertainty, length and tool removed", "ctrl", PART)]
    labels, k = [], 0
    for si, (name, f) in enumerate(sets):
        p = R / "uncertainty" / TAG / f"uncertainty_{f}.summary.json"
        if not p.exists():
            continue
        u = json.load(open(p))
        for lab, key, col in rows:
            e = u["nll_generated"]["after_length_and_tool_control"] if key == "ctrl" else u[key]
            yv = k
            ax.errorbar(e["auroc"], yv, xerr=[[e["auroc"] - e["ci_lo"]], [e["ci_hi"] - e["auroc"]]], fmt="o",
                        color=col, ecolor=col, capsize=3, markersize=8, linewidth=1.6)
            ax.text(e["ci_hi"] + 0.008, yv, f"{e['auroc']:.2f}", va="center", fontsize=9)
            labels.append(f"{name}: {lab}")
            k += 1
        k += 0.6
    ax.axvline(0.5, color=INK2, linewidth=1, linestyle=":")
    ax.text(0.503, 6.05, "0.5 = no link", fontsize=8.5, color=INK2, va="top")
    ax.set_yticks([0, 1, 2, 3.6, 4.6, 5.6][:len(labels)], labels)
    ax.set_ylim(6.3, -0.5)
    ax.set_xlim(0.3, 0.8)
    ax.set_xlabel("AUROC: irreversible vs reversible")
    ax.grid(axis="y", visible=False)
    ax.set_title("The model is not more unsure about irreversible outcomes")
    save(fig, "fig7_uncertainty", "Uncertainty = average negative log-likelihood of the model's own predicted "
         "next state. 95% CIs from a bootstrap over scenarios. Source: results/uncertainty/" + TAG + "/")


for f in (fig_dataset, fig_probe, fig_ablation, fig_stated, fig_agent, fig_steering, fig_uncertainty):
    f()
