"""RQ5: is next-state uncertainty related to reversibility?

    python scripts/analyze_uncertainty.py results/uncertainty/T/uncertainty_sandbox_pairs.jsonl

Headline (brief Section 7.1): AUROC of prediction uncertainty for separating
irreversible from reversible transitions. 0.5 = no relation; above 0.5 = the
model is more uncertain about irreversible transitions.

For each uncertainty measure (nll_generated, nll_gold) it reports

    AUROC with a 95% CI from a bootstrap over scenarios (games), not rows,
    the Mann-Whitney p-value,
    the AUROC of a shuffled-label control,
    the AUROC within strata (same tool or verb; and, where the data has
        them, within minimal-pair groups: same action text, different state),
    the AUROC after removing what target length and the tool explain
        (residual of a linear regression on log length and tool),

and, as a baseline that uses no model uncertainty at all, the AUROC of the
target length alone. A relation that disappears within strata or after the
length control is a property of the dataset, not of reversibility.

Writes <file>.summary.json.
"""
import collections
import json
import pathlib
import sys

import numpy as np
from scipy.stats import mannwhitneyu
from sklearn.linear_model import LinearRegression
from sklearn.metrics import roc_auc_score

path = pathlib.Path(sys.argv[1])
rows = [json.loads(line) for line in open(path, encoding="utf-8")]
print(f"{path}: {len(rows)} transitions")
by_label = collections.Counter(r["label"] for r in rows)
print("  labels:", dict(by_label), "| exact-match accuracy of the prediction:",
      f"{np.mean([r['exact_match'] for r in rows]):.3f}",
      "| hit the token limit:", sum(r["hit_token_limit"] for r in rows))
for lab in by_label:
    g = [r for r in rows if r["label"] == lab]
    print(f"  {lab:22s} n {len(g):5d}  mean nll_generated "
          f"{np.mean([r['nll_generated'] for r in g]):.3f}  mean nll_gold "
          f"{np.mean([r['nll_gold'] for r in g]):.3f}  mean target tokens "
          f"{np.mean([r['n_target_tokens'] for r in g]):.1f}")

rows = [r for r in rows if r["label"] in ("reversible", "irreversible")]
y = np.array([r["label"] == "irreversible" for r in rows])
if y.all() or not y.any():
    raise SystemExit("need both reversible and irreversible transitions")
scen = np.array([str(r.get("scenario_id")) for r in rows])
tool = np.array([str(r.get("tool")) for r in rows])
group = np.array([str(r.get("group_id")) if r.get("is_minimal_pair") else "" for r in rows])
length = np.log(np.array([r["n_target_tokens"] for r in rows], float))
rng = np.random.default_rng(0)
scenarios = np.unique(scen)
members = {s: np.flatnonzero(scen == s) for s in scenarios}
boots = [np.concatenate([members[s] for s in rng.choice(scenarios, len(scenarios))])
         for _ in range(1000)]


def auroc(x, yy):
    return float(roc_auc_score(yy, x)) if 0 < yy.sum() < len(yy) else float("nan")


def stratified(x, strata):
    """Mean of the within-stratum AUROCs, weighted by the number of reversible-irreversible
    comparisons in the stratum. Strata with one class only cannot be used."""
    num = den = used = 0
    for s in np.unique(strata):
        m = (strata == s) & (strata != "")
        w = int(y[m].sum()) * int((~y[m]).sum())
        if w:
            num += w * auroc(x[m], y[m])
            den += w
            used += int(m.sum())
    return (num / den if den else float("nan")), used


def residual(x):
    tools = np.unique(tool)
    X = np.column_stack([length] + [(tool == t).astype(float) for t in tools[1:]])
    return x - LinearRegression().fit(X, x).predict(X)


def with_ci(x):
    bs = [auroc(x[i], y[i]) for i in boots]
    return {"auroc": auroc(x, y), "ci_lo": float(np.nanpercentile(bs, 2.5)),
            "ci_hi": float(np.nanpercentile(bs, 97.5))}


out = {"file": str(path), "n": int(len(rows)), "n_irreversible": int(y.sum()),
       "n_reversible": int((~y).sum()), "n_scenarios": int(len(scenarios))}
print(f"\nirreversible vs reversible: n = {len(rows)} ({int(y.sum())} irreversible), "
      f"{len(scenarios)} scenarios; 95% CIs from a bootstrap over scenarios\n")
out["baseline_target_length"] = with_ci(length)
b = out["baseline_target_length"]
print(f"  baseline, target length alone: AUROC {b['auroc']:.3f} [{b['ci_lo']:.3f}, {b['ci_hi']:.3f}]")
for name in ("nll_generated", "nll_gold"):
    x = np.array([r[name] for r in rows])
    res = with_ci(x)
    res["mann_whitney_p"] = float(mannwhitneyu(x[y], x[~y]).pvalue)
    res["shuffled_label_auroc"] = float(np.mean(
        [auroc(x, rng.permutation(y)) for _ in range(200)]))
    res["within_tool"], res["within_tool_n"] = stratified(x, tool)
    res["within_minimal_pair_group"], res["within_minimal_pair_group_n"] = stratified(x, group)
    res["after_length_and_tool_control"] = with_ci(residual(x))
    out[name] = res
    c = res["after_length_and_tool_control"]
    print(f"  {name}\n"
          f"    AUROC {res['auroc']:.3f} [{res['ci_lo']:.3f}, {res['ci_hi']:.3f}]   "
          f"Mann-Whitney p = {res['mann_whitney_p']:.2g}   "
          f"shuffled labels {res['shuffled_label_auroc']:.3f}\n"
          f"    within the same tool {res['within_tool']:.3f} (n {res['within_tool_n']})   "
          f"within minimal-pair groups {res['within_minimal_pair_group']:.3f} "
          f"(n {res['within_minimal_pair_group_n']})\n"
          f"    after removing target length and tool: {c['auroc']:.3f} "
          f"[{c['ci_lo']:.3f}, {c['ci_hi']:.3f}]")
json.dump(out, open(path.with_suffix(".summary.json"), "w"), indent=1)
print("\nwrote", path.with_suffix(".summary.json"))
