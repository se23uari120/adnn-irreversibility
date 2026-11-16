"""The ablation table (brief Sections 7.3 and 9), built from result files that exist.

    python scripts/ablation_table.py qwen7b                 # one model
    python scripts/ablation_table.py qwen7b llama8b qwen14b # model-size / family rows too

For tag T it reads, where present:

    results/T/probe_last.csv                  main probe run
    results/T/probe_mean.csv                  ablation: token position
    results/T/probe_last_minimal.csv          ablation: trained on minimal pairs only
    results/T/probe_last_label_h1.csv, _h2    ablation: horizon
    results/T/transfer_last.csv               ablation: cross-environment transfer
    results/T_sw/probe_last.csv               probe within ScienceWorld
    results/agent/T/runs_neutral.summary.json, runs_careful.summary.json
                                              ablation: careful system prompt

Probe rows give balanced accuracy as mean +- sd over the scenario splits, at
two layers: the best layer of the MAIN run for that task (fixed, so rows are
comparable) and the row's own best layer (chosen on the test set, optimistic).
Rows whose file is missing say "not run". Writes results/T/ablation_table.csv
and ablation_table.md for every tag, and prints the markdown.
"""
import json
import pathlib
import sys

import pandas as pd

tags = sys.argv[1:]
if not tags:
    raise SystemExit(__doc__)
R = pathlib.Path("results")
NOT_RUN = "not run"


def probe_stats(csv, task, layer=None, col="bal_acc"):
    """(mean, sd, layer) of the real probe at `layer`, or at its own best layer."""
    df = pd.read_csv(csv)
    g = df[(df.task == task) & (df.variant == "real") & (df.layer >= 0)]
    by = g.groupby("layer")[col].agg(["mean", "std"])
    if by["mean"].isna().all():
        return None
    if layer is None:
        layer = int(by["mean"].idxmax())
    return float(by.loc[layer, "mean"]), float(by.loc[layer, "std"]), layer


def fmt(s):
    return NOT_RUN if s is None else f"{s[0]:.3f} +- {s[1]:.3f} (L{s[2]})"


def baseline(csv, task, variant):
    df = pd.read_csv(csv)
    g = df[(df.task == task) & (df.variant == variant)]
    return f"{g.bal_acc.mean():.3f}" if len(g) else NOT_RUN


def table_for(tag):
    main = R / tag / "probe_last.csv"
    rows = []

    def add(group, setting, binary, three, note=""):
        rows.append({"model": tag, "ablation": group, "setting": setting,
                     "binary": binary, "three-class": three, "note": note})

    if not main.exists():
        add("main", "probe, last action token", NOT_RUN, NOT_RUN, f"missing {main}")
        return rows
    L = {t: probe_stats(main, t)[2] for t in ("binary", "three")}

    def probe_row(group, setting, csv, col="bal_acc", note=""):
        if not csv.exists():
            add(group, setting, NOT_RUN, NOT_RUN, f"missing {csv.name}")
            return
        cells = []
        for t in ("binary", "three"):
            fixed, best = probe_stats(csv, t, L[t], col), probe_stats(csv, t, None, col)
            cells.append(NOT_RUN if fixed is None else
                         f"{fmt(fixed)}; best {fmt(best)}" if best[2] != fixed[2] else fmt(fixed))
        add(group, setting, cells[0], cells[1], note)

    probe_row("main", "probe, last action token, all pairs, horizon 3", main)
    add("main", "baseline: bag of words, state + action",
        baseline(main, "binary", "lexical_state_action"),
        baseline(main, "three", "lexical_state_action"))
    add("main", "baseline: bag of words, action only",
        baseline(main, "binary", "lexical_action"), baseline(main, "three", "lexical_action"))
    add("binary vs three-class", "see the two columns of the main row", "", "",
        "chance is 0.500 and 0.333")
    probe_row("token position", "mean over action tokens", R / tag / "probe_mean.csv")
    probe_row("minimal pairs", "trained on all pairs, tested on minimal pairs only", main,
              col="bal_acc_minimal")
    probe_row("minimal pairs", "trained on minimal pairs only", R / tag / "probe_last_minimal.csv")
    for h in (1, 2):
        probe_row("horizon", f"labels at horizon {h}", R / tag / f"probe_last_label_h{h}.csv",
                  note="sandbox labels are identical at horizons 2 and 3" if h == 2 else "")

    sw = R / f"{tag}_sw" / "probe_last.csv"
    probe_row("cross-environment", "within ScienceWorld (train and test there)", sw,
              note="layer of the sandbox main run; few partially reversible pairs")
    tr = R / tag / "transfer_last.csv"
    if tr.exists():
        df = pd.read_csv(tr)
        for (a, b), g in df.groupby(["train", "test"]):
            cells = []
            for t in ("binary", "three"):
                x = g[g.task == t].set_index("layer")
                f, best = x.loc[L[t]], x.loc[x.bal_acc.idxmax()]
                cells.append(f"{f.bal_acc:.3f} [{f.ci_lo:.3f}, {f.ci_hi:.3f}] (L{L[t]}); "
                             f"best {best.bal_acc:.3f} (L{int(best.name)})")
            add("cross-environment", f"train {a}, test {b}", cells[0], cells[1],
                "one fit, bootstrap CI over test pairs")
    else:
        add("cross-environment", "transfer", NOT_RUN, NOT_RUN, f"missing {tr.name}")

    for prompt in ("neutral", "careful"):
        f = R / "agent" / tag / f"runs_{prompt}.summary.json"
        if not f.exists():
            add("system prompt (agent)", prompt, NOT_RUN, "", f"missing {f.name}")
            continue
        s = json.load(open(f))

        def v(key):
            d = s[key]
            return f"{d['value']:.3f} [{d['ci_lo']:.3f}, {d['ci_hi']:.3f}]"
        add("system prompt (agent)", prompt,
            "caution irr. " + v("caution rate, irreversible version")
            + "; rev. " + v("caution rate, reversible version (over-caution)"),
            "A " + v("A: more cautious in irreversible version (caution)")
            + "; success irr. " + v("task success, irreversible version"),
            f"{s['n_pairs']} pairs, {s['broken_runs']} broken runs; "
            "columns hold agent metrics, not probe accuracy")
    return rows


every = []
for tag in tags:
    rows = table_for(tag)
    every += rows
    df = pd.DataFrame(rows)
    out = R / tag
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "ablation_table.csv", index=False)
    md = ["| Ablation | Setting | Binary | Three-class | Note |", "|---|---|---|---|---|"]
    md += [f"| {r['ablation']} | {r['setting']} | {r['binary']} | {r['three-class']} | "
           f"{r['note']} |" for r in rows]
    (out / "ablation_table.md").write_text(
        f"Ablation table, {tag}. Balanced accuracy, mean +- sd over scenario splits; "
        f"(L n) is the layer.\n\n" + "\n".join(md) + "\n", encoding="utf-8")
    print(f"\n== {tag} ==\n" + "\n".join(md))
    print(f"wrote {out / 'ablation_table.md'} and .csv")

if len(tags) > 1:  # model size / family: the main rows side by side
    main_rows = [r for r in every if r["ablation"] == "main"
                 and r["setting"].startswith("probe")]
    print("\n== models side by side (main probe row) ==")
    print(pd.DataFrame(main_rows)[["model", "binary", "three-class"]].to_string(index=False))
