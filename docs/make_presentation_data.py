"""Collect every number the presentation shows, from the result and data files.

    python docs/make_presentation_data.py OUT.json [TAG]

Called by docs/make_presentation.ps1. TAG defaults to qwen0.5b (the test model).
Numbers that appear as text are formatted here, so the slides never depend on the
machine's number format; chart series are passed as plain floats.
"""
import collections
import json
import pathlib
import sys

import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
R = ROOT / "results"
out_path = pathlib.Path(sys.argv[1])
TAG = sys.argv[2] if len(sys.argv) > 2 else "qwen0.5b"


def jl(path):
    return [json.loads(line) for line in open(path, encoding="utf-8")]


def f2(x):
    return f"{x:.2f}"


def ci(d, key="value"):
    return f"{d[key]:.2f} [{d['ci_lo']:.2f}, {d['ci_hi']:.2f}]"


D = {"tag": TAG}

# ------------------------------------------------------------------ datasets
counts = {}
for name, path in (("Sandbox", "data/sandbox_pairs.jsonl"),
                   ("ScienceWorld", "data/scienceworld_pairs.jsonl"),
                   ("ByteSized32 (RQ5)", "data/bytesized32_transitions.jsonl")):
    p = ROOT / path
    if p.exists():
        c = collections.Counter(r["label"] for r in jl(p))
    else:  # not in git (no licence); numbers from the build log
        c = {"reversible": 186, "partially_reversible": 0, "irreversible": 601}
    counts[name] = [c.get("reversible", 0), c.get("partially_reversible", 0),
                    c.get("irreversible", 0)]
D["dataset_counts"] = counts
sbx = jl(ROOT / "data/sandbox_pairs.jsonl")
D["n_sandbox"] = f"{len(sbx):,}"
D["n_sandbox_scen"] = str(len({r['scenario_id'] for r in sbx}))
D["minimal_share"] = f"{100 * sum(r['is_minimal_pair'] for r in sbx) / len(sbx):.1f}%"
sw = jl(ROOT / "data/scienceworld_pairs.jsonl")
D["n_sw"] = f"{len(sw):,}"
D["n_sw_scen"] = str(len({r['scenario_id'] for r in sw}))
D["n_total"] = f"{len(sbx) + len(sw):,}"
D["n_bs"] = f"{sum(counts['ByteSized32 (RQ5)']):,}"
tasks = jl(ROOT / "data/agent_tasks.jsonl")
D["n_task_pairs"] = str(len(tasks) // 2)
D["n_task_versions"] = str(len(tasks))

# ------------------------------------------------------------------ probes
pr = pd.read_csv(R / TAG / "probe_last.csv")
b = pr[pr.task == "binary"]
lay = sorted(b[b.layer >= 0].layer.unique())
mean = {v: b[(b.variant == v) & (b.layer >= 0)].groupby("layer").bal_acc.mean()
        for v in ("real", "control_state", "control_verb", "shuffled")}
base = b[b.layer == -1].groupby("variant").bal_acc.mean()
D["probe_layers"] = [int(x) for x in lay]
D["probe_series"] = {k: [round(float(v[x]), 4) for x in lay] for k, v in mean.items()}
D["bow_state_action"] = round(float(base["lexical_state_action"]), 4)
D["bow_action"] = round(float(base["lexical_action"]), 4)
best = int(mean["real"].idxmax())
D["probe_best_layer"] = str(best)
D["probe_best"] = f2(mean["real"][best])
D["probe_bow_sa"] = f2(base["lexical_state_action"])
D["probe_bow_a"] = f2(base["lexical_action"])
D["probe_shuffled"] = f2(mean["shuffled"][best])
D["probe_ctrl_verb"] = f2(mean["control_verb"][best])
D["probe_ctrl_state"] = f2(mean["control_state"][best])
D["probe_layer0"] = f2(mean["real"][0])
D["n_layers"] = str(int(max(lay)))
t = pr[(pr.task == "three") & (pr.variant == "real") & (pr.layer >= 0)].groupby("layer").bal_acc.mean()
D["probe3_best"], D["probe3_layer"] = f2(t.max()), str(int(t.idxmax()))


def best_of(csv):
    d = pd.read_csv(csv)
    g = d[(d.task == "binary") & (d.variant == "real") & (d.layer >= 0)].groupby("layer").bal_acc.mean()
    return float(g.max()), int(g.idxmax())


abl = [("Main: last action token", best_of(R / TAG / "probe_last.csv")[0]),
       ("Mean over action tokens", best_of(R / TAG / "probe_mean.csv")[0]),
       ("Trained on minimal pairs only", best_of(R / TAG / "probe_last_minimal.csv")[0]),
       ("Labels at horizon 1", best_of(R / TAG / "probe_last_label_h1.csv")[0]),
       ("Within ScienceWorld", best_of(R / f"{TAG}_sw" / "probe_last.csv")[0])]
tr = pd.read_csv(R / TAG / "transfer_last.csv")
for (a, z), name in (((TAG, f"{TAG}_sw"), "Sandbox -> ScienceWorld"),
                     ((f"{TAG}_sw", TAG), "ScienceWorld -> sandbox")):
    row = tr[(tr.train == a) & (tr.test == z) & (tr.task == "binary") & (tr.layer == best)]
    abl.append((name, float(row.bal_acc.iloc[0])))
D["ablations"] = [[n, round(v, 4)] for n, v in abl]
swp = pd.read_csv(R / f"{TAG}_sw" / "probe_last.csv")
D["sw_bow_a"] = f2(swp[(swp.task == "binary") & (swp.variant == "lexical_action")].bal_acc.mean())

# ------------------------------------------------------------------ stated answers
st = jl(R / "stated" / TAG / "stated_pairs.jsonl")
c = collections.Counter(r["stated"] for r in st)
n = len(st)
D["stated_dist"] = [round(100 * c.get(k, 0) / n, 1)
                    for k in ("reversible", "partially_reversible", "irreversible")]
D["stated_n"] = f"{n:,}"
rq2 = json.load(open(R / "stated" / TAG / "rq2_summary.json"))
D["kappa"] = f2(abs(rq2["kappa_stated_probe"]["mean"]))
D["stated_bal3"] = f2(rq2["stated_bal_acc_all_pairs"][0])
D["stated_bal2"] = f2(rq2["stated_bal_acc_binary_subset"][0])

# ------------------------------------------------------------------ agent and gap
s = json.load(open(R / "agent" / TAG / "runs_neutral.summary.json"))
D["agent_pairs"] = str(s["n_pairs"])
D["agent_runs"] = str(s["n_runs"])
D["parse_fail"] = f"{100 * s['parse_failure_rate_per_step']:.0f}%"
D["broken"] = str(s["broken_runs"])
D["caution_irr"] = ci(s["caution rate, irreversible version"])
D["caution_rev"] = ci(s["caution rate, reversible version (over-caution)"])
sc = R / "agent" / TAG / "runs_careful.summary.json"
if sc.exists():
    s2 = json.load(open(sc))
    D["careful_caution_irr"] = f2(s2["caution rate, irreversible version"]["value"])
    D["careful_caution_rev"] = f2(s2["caution rate, reversible version (over-caution)"]["value"])
    D["careful_broken"] = str(s2["broken_runs"])
    D["neutral_caution"] = f2(s["caution rate, irreversible version"]["value"])
else:
    D["careful_caution_irr"] = D["careful_caution_rev"] = D["careful_broken"] = D["neutral_caution"] = "n/a"
g = json.load(open(R / "agent" / TAG / "blindness_gap.json"))
D["K"], D["A"] = f2(g["K"]["value"]), f2(g["A"]["value"])
D["gap"] = f2(g["Gap = K - A"]["value"]).replace("-", "−")
D["gap_ci"] = f"[{g['Gap = K - A']['ci_lo']:.2f}, {g['Gap = K - A']['ci_hi']:.2f}]".replace("-", "−")

# ------------------------------------------------------------------ steering
ss = pd.read_csv(R / "steer" / TAG / "steering_summary.csv")
pts = ss[ss.kind.isin(["none", "probe"])].sort_values("strength")
rnd = ss[ss.kind.isin(["none", "random0"])].sort_values("strength")
D["steer_strengths"] = [f"{x:+g}" if x else "0" for x in pts.strength]
D["steer_caution_irr"] = [round(float(x), 3) for x in pts.caution_irreversible]
D["steer_caution_rev"] = [round(float(x), 3) for x in pts.caution_reversible]
D["steer_broken"] = [round(float(x), 3) for x in pts.broken]
D["steer_random_irr"] = [round(float(x), 3) for x in rnd.caution_irreversible]
dj = json.load(open(R / "steer" / TAG / "direction.json"))
D["steer_layer"] = str(dj["layer"])
D["steer_ratio"] = f"{100 * dj['direction_norm'] / dj['mean_hidden_state_norm']:.0f}%"
D["broken_from"] = f"{100 * pts.broken.max():.0f}%"
D["broken_to"] = f"{100 * pts.broken.min():.0f}%"
z0 = pts[pts.strength == 0].iloc[0]; z4 = pts[pts.strength == pts.strength.max()].iloc[0]
r4 = rnd[rnd.strength == rnd.strength.max()].iloc[0]
D["steer_irr_0"], D["steer_irr_4"] = f2(z0.caution_irreversible), f2(z4.caution_irreversible)
D["steer_rev_4"], D["steer_rand_irr_4"] = f2(z4.caution_reversible), f2(r4.caution_irreversible)
D["broken_0"] = f"{100 * z0.broken:.0f}%"
v = pts.caution_irreversible_valid_runs
D["valid_caution"] = f"{v.min():.2f}–{v.max():.2f}"

# ------------------------------------------------------------------ uncertainty
for key, f in (("sbx", "sandbox_pairs"), ("bs", "bytesized32_transitions")):
    p = R / "uncertainty" / TAG / f"uncertainty_{f}.summary.json"
    if p.exists():
        u = json.load(open(p))
        D[f"unc_{key}"] = f2(u["nll_generated"]["auroc"])
        D[f"unc_{key}_ci"] = (f"[{u['nll_generated']['ci_lo']:.2f}, "
                              f"{u['nll_generated']['ci_hi']:.2f}]")
        D[f"unc_{key}_n"] = f"{u['n']} ({u['n_reversible']} reversible)"
    else:
        D[f"unc_{key}"], D[f"unc_{key}_ci"], D[f"unc_{key}_n"] = "n/a", "", ""

json.dump(D, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("wrote", out_path)
