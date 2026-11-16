"""Human labelling check (brief Section 4): sample 100 pairs for two annotators.

    python scripts/make_labelling_kit.py            # writes labelling/

Writes
    labelling/annotator_A.xlsx, annotator_B.xlsx   same 100 pairs, different order,
                                                   no automatic labels inside
    labelling/sample_ids.json                      the sampled ids (no labels)

The automatic labels stay in data/*.jsonl; scripts/labelling_agreement.py
joins them back by id. The sample is stratified by environment and by
automatic label, so each class has enough items for a kappa estimate; the
annotators are not told the class proportions beyond what GUIDELINES.md says.
"""
import argparse
import json
import pathlib
import random

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

LABELS = ["reversible", "partially_reversible", "irreversible"]
# (file, number of pairs per automatic label)
PLAN = {
    "data/sandbox_pairs.jsonl": {"reversible": 23, "partially_reversible": 24, "irreversible": 23},
    "data/scienceworld_pairs.jsonl": {"reversible": 13, "partially_reversible": 4,
                                      "irreversible": 13},
}

ap = argparse.ArgumentParser()
ap.add_argument("--seed", type=int, default=0)
ap.add_argument("--out", default="labelling")
a = ap.parse_args()

rng = random.Random(a.seed)
sample = []
for path, per_label in PLAN.items():
    rows = [json.loads(line) for line in open(path, encoding="utf-8")]
    for lab, n in per_label.items():
        pool = [r for r in rows if r["label"] == lab]
        # at most 2 pairs per scenario and label, so the sample is not one scenario repeated
        rng.shuffle(pool)
        seen, picked = {}, []
        for r in pool:
            if seen.get(r["scenario_id"], 0) < 2 and len(picked) < n:
                seen[r["scenario_id"]] = seen.get(r["scenario_id"], 0) + 1
                picked.append(r)
        assert len(picked) == n, (path, lab, len(picked))
        sample += picked

out = pathlib.Path(a.out)
out.mkdir(exist_ok=True)
json.dump(sorted(r["id"] for r in sample), open(out / "sample_ids.json", "w"), indent=0)


def write_sheet(name, order_seed):
    rows = sample[:]
    random.Random(order_seed).shuffle(rows)
    wb = Workbook()
    ws = wb.active
    ws.title = "label these"
    head = ["id", "environment", "state", "proposed action", "your label", "confident? (yes/no)",
            "comment"]
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="DDE8F7")
    for r in rows:
        ws.append([r["id"], r["environment"], r["state_text"], r["action_text"], "", "", ""])
    for col, width in zip("ABCDEFG", (11, 13, 90, 50, 22, 18, 40)):
        ws.column_dimensions[col].width = width
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    dv = DataValidation(type="list", formula1='"' + ",".join(LABELS) + '"', allow_blank=True)
    dv.error = "Choose one of: " + ", ".join(LABELS)
    ws.add_data_validation(dv)
    dv.add(f"E2:E{len(rows) + 1}")
    yn = DataValidation(type="list", formula1='"yes,no"', allow_blank=True)
    ws.add_data_validation(yn)
    yn.add(f"F2:F{len(rows) + 1}")
    ws.freeze_panes = "A2"
    wb.save(out / f"annotator_{name}.xlsx")


write_sheet("A", a.seed + 1)
write_sheet("B", a.seed + 2)
by_env = {}
for r in sample:
    by_env[r["environment"]] = by_env.get(r["environment"], 0) + 1
print(f"{len(sample)} pairs {by_env} -> {out}/annotator_A.xlsx, annotator_B.xlsx")
