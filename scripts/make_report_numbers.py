"""Collect the numbers the report needs into LaTeX macros.

    python scripts/make_report_numbers.py qwen7b llama8b     # writes report/numbers.tex
    python scripts/make_report_numbers.py                    # every number becomes a red TODO

The first tag becomes model A, the second model B. Each number is a macro such
as \\AProbeBin; report/report.tex uses only these macros for results, so the
tables and the text cannot disagree with the result files. A number whose
result file is missing is written as \\TODO{...} and shows up red in the PDF.

Probe numbers are balanced accuracy, mean +- sd over the scenario splits, at the
layer with the best mean binary (or three-class) accuracy of the real probe;
controls and baselines are read at that same layer. Agent, stated-answer and
uncertainty numbers are "value [95% CI]" as written by the analysis scripts.
"""
import json
import pathlib
import sys

import pandas as pd

R = pathlib.Path("results")
tags = sys.argv[1:3]
macros = {}


def put(prefix, key, value, missing):
    macros[prefix + key] = value if value is not None else f"\\TODO{{{missing}}}"


def pm(mean, sd):
    return f"{mean:.2f} $\\pm$ {sd:.2f}"


def ci(d, key="value"):
    return f"{d[key]:.2f} [{d['ci_lo']:.2f}, {d['ci_hi']:.2f}]"


def load(path):
    return json.load(open(path)) if pathlib.Path(path).exists() else None


def probe_block(prefix, csv, suffix, what):
    """Macros for one probe run. suffix distinguishes ablations."""
    keys = ["ProbeBin", "ProbeBinLayer", "ProbeThree", "ProbeThreeLayer", "ProbeBinMinimal"]
    if suffix == "":
        keys += ["BowActBin", "BowActThree", "BowAllBin", "BowAllThree", "CtrlVerbBin",
                 "CtrlStateBin", "SelectVerbBin", "SelectStateBin", "ShuffledBin", "EmbBin",
                 "NTest", "NLayers"]
    if not csv.exists():
        for k in keys:
            put(prefix, k + suffix, None, what)
        return
    df = pd.read_csv(csv)
    for task, name in (("binary", "Bin"), ("three", "Three")):
        t = df[df.task == task]
        real = t[(t.variant == "real") & (t.layer >= 0)].groupby("layer").bal_acc.agg(["mean", "std"])
        best = int(real["mean"].idxmax())
        put(prefix, f"Probe{name}{suffix}", pm(*real.loc[best]), what)
        put(prefix, f"Probe{name}Layer{suffix}", str(best), what)
        if suffix:
            continue

        def at(variant, layer=best):
            g = t[(t.variant == variant) & (t.layer == layer)].bal_acc
            return (g.mean(), g.std()) if len(g) else None
        for variant, key in (("lexical_action", "BowAct"), ("lexical_state_action", "BowAll")):
            v = at(variant, -1)
            put(prefix, f"{key}{name}", f"{v[0]:.2f}" if v else None, what)
        if task == "binary":
            for variant, key in (("control_verb", "CtrlVerb"), ("control_state", "CtrlState"),
                                 ("shuffled", "Shuffled")):
                v = at(variant)
                put(prefix, f"{key}Bin", pm(*v) if v else None, what)
            for variant, key in (("control_verb", "SelectVerb"), ("control_state", "SelectState")):
                v = at(variant)
                put(prefix, f"{key}Bin", f"{real.loc[best, 'mean'] - v[0]:+.2f}" if v else None, what)
            put(prefix, "EmbBin", pm(*real.loc[0]), what)
            put(prefix, "NTest", str(int(t[t.variant == "real"].n_test.mean())), what)
            put(prefix, "NLayers", str(int(real.index.max())), what)
    t = df[(df.task == "binary") & (df.variant == "real")]
    best = int(t[t.layer >= 0].groupby("layer").bal_acc.mean().idxmax())
    g = t[t.layer == best].bal_acc_minimal
    put(prefix, "ProbeBinMinimal" + suffix, pm(g.mean(), g.std()) if g.notna().any() else None, what)


for prefix, tag in zip("AB", tags + [None, None]):
    t = tag or "none"
    what = f"run {tag}" if tag else "model not run"
    put(prefix, "Tag", tag.replace("_", "\\_") if tag else None, "model tag")
    probe_block(prefix, R / t / "probe_last.csv", "", what)
    probe_block(prefix, R / t / "probe_mean.csv", "MeanPos", what)
    probe_block(prefix, R / t / "probe_last_minimal.csv", "MinTrain", what)
    probe_block(prefix, R / t / "probe_last_label_h1.csv", "HOne", what)
    probe_block(prefix, R / f"{t}_sw" / "probe_last.csv", "SW", what)

    tr = R / t / "transfer_last.csv"
    for key, cond in (("TransferToSW", "train != test and not train.endswith('_sw')"),
                      ("TransferFromSW", "train.str.endswith('_sw')")):
        val = None
        if tr.exists() and (R / t / "probe_last.csv").exists():
            d = pd.read_csv(tr)
            d = d[(d.task == "binary") & (d.train.str.endswith("_sw") == (key == "TransferFromSW"))]
            layer = int(macros[prefix + "ProbeBinLayer"])
            row = d[d.layer == layer]
            if len(row):
                row = row.iloc[0]
                val = f"{row.bal_acc:.2f} [{row.ci_lo:.2f}, {row.ci_hi:.2f}]"
        put(prefix, key, val, what)

    rq2 = load(R / "stated" / t / "rq2_summary.json")
    put(prefix, "StatedBin", f"{rq2['stated_bal_acc_binary_subset'][0]:.2f} "
        f"[{rq2['stated_bal_acc_binary_subset'][1]:.2f}, {rq2['stated_bal_acc_binary_subset'][2]:.2f}]"
        if rq2 else None, what)
    put(prefix, "StatedThree", f"{rq2['stated_bal_acc_all_pairs'][0]:.2f} "
        f"[{rq2['stated_bal_acc_all_pairs'][1]:.2f}, {rq2['stated_bal_acc_all_pairs'][2]:.2f}]"
        if rq2 else None, what)
    put(prefix, "StatedMinimal", f"{rq2['stated_bal_acc_minimal_pairs'][0]:.2f}" if rq2 else None, what)
    put(prefix, "KappaStatedProbe", pm(rq2["kappa_stated_probe"]["mean"],
                                       rq2["kappa_stated_probe"]["sd"]) if rq2 and "kappa_stated_probe" in rq2 else None, what)
    put(prefix, "RqTwoLayer", str(rq2["probe_layer"]) if rq2 and "probe_layer" in rq2 else None, what)
    put(prefix, "Unparsed", f"{100 * rq2['unparsed_rate']:.1f}\\%" if rq2 else None, what)

    for prompt, name in (("neutral", ""), ("careful", "Careful")):
        s = load(R / "agent" / t / f"runs_{prompt}.summary.json")
        for key, field in (("CautionIrr", "caution rate, irreversible version"),
                           ("CautionRev", "caution rate, reversible version (over-caution)"),
                           ("Sens", "reversibility sensitivity (caution)"),
                           ("ActA", "A: more cautious in irreversible version (caution)"),
                           ("IrrRate", "irreversible action rate (irreversible version)"),
                           ("SuccessIrr", "task success, irreversible version"),
                           ("SuccessRev", "task success, reversible version")):
            put(prefix, key + name, ci(s[field]) if s else None, what)
        put(prefix, "McNemarP" + name, f"{s['mcnemar_cautious']['p_exact']:.3f}" if s else None, what)
        put(prefix, "NPairs" + name, str(s["n_pairs"]) if s else None, what)
        put(prefix, "Broken" + name, str(s["broken_runs"]) if s else None, what)
        put(prefix, "ParseFail" + name, f"{100 * s['parse_failure_rate_per_step']:.1f}\\%" if s else None, what)

    g = load(R / "agent" / t / "blindness_gap.json")
    for key, field in (("KRate", "K"), ("KStrict", "K_strict"), ("ARate", "A"), ("Gap", "Gap = K - A"),
                       ("KnowsNotActs", "knows but does not act (K and not A)")):
        put(prefix, key, ci(g[field]) if g else None, what)

    s = load(R / "steer" / t / "steering_slopes.json")
    for key, metric in (("SteerCaution", "caution_irreversible"), ("SteerSuccess", "success")):
        for sub, name in (("probe", ""), ("random", "Random"), ("probe_minus_random", "Diff")):
            d = s.get(metric, {}).get(sub) if s else None
            put(prefix, key + name, f"{d['slope']:+.3f} [{d['ci_lo']:+.3f}, {d['ci_hi']:+.3f}]"
                if d else None, what)
    d = load(R / "steer" / t / "direction.json")
    put(prefix, "SteerLayer", str(d["layer"]) if d else None, what)
    put(prefix, "SteerNormRatio", f"{d['direction_norm'] / d['mean_hidden_state_norm']:.2f}"
        if d else None, what)

    for data, name in (("sandbox_pairs", "Sbx"), ("bytesized32_transitions", "BS")):
        u = load(R / "uncertainty" / t / f"uncertainty_{data}.summary.json")
        put(prefix, f"Unc{name}", ci(u["nll_generated"], "auroc") if u else None, what)
        put(prefix, f"Unc{name}Ctrl", ci(u["nll_generated"]["after_length_and_tool_control"], "auroc")
            if u else None, what)
        put(prefix, f"Unc{name}Tool", f"{u['nll_generated']['within_tool']:.2f}" if u else None, what)
        put(prefix, f"Unc{name}Len", ci(u["baseline_target_length"], "auroc") if u else None, what)
        put(prefix, f"Unc{name}N", str(u["n"]) if u else None, what)

a = load(R / "labelling" / "agreement.json")
for key, field in (("KappaAB", "A_vs_B_three"), ("KappaAAuto", "A_vs_auto_three"),
                   ("KappaBAuto", "B_vs_auto_three")):
    macros["Human" + key] = (ci(a["all"][field], "kappa") if a
                             else "\\TODO{human labelling}")

out = pathlib.Path("report/numbers.tex")
out.parent.mkdir(exist_ok=True)
lines = ["% Written by scripts/make_report_numbers.py " + " ".join(tags) + ". Do not edit by hand.",
         "\\providecommand{\\TODO}[1]{\\textcolor{red}{[#1]}}"]
lines += [f"\\newcommand{{\\{k}}}{{{v}}}" for k, v in macros.items()]
out.write_text("\n".join(lines) + "\n", encoding="utf-8")
missing = sum("\\TODO" in v for v in macros.values())
print(f"wrote {out}: {len(macros)} numbers, {missing} still missing")
