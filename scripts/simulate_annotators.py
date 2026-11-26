"""SIMULATED annotators, for testing the labelling pipeline only. NOT human data.

    python scripts/simulate_annotators.py

Copies the two blank sheets from labelling/ into labelling/SIMULATED_NOT_HUMAN/ and
fills them with the automatic label plus random noise (annotator A changes 15% of the
labels at random, annotator B 25%). The point is to check that
scripts/labelling_agreement.py runs end to end before the real check is done.

Never report these numbers as human agreement. The real check needs two people to fill
labelling/annotator_A.xlsx and labelling/annotator_B.xlsx (see labelling/GUIDELINES.md).
Run the agreement script on these files with a separate output folder:

    python scripts/labelling_agreement.py labelling/SIMULATED_NOT_HUMAN/annotator_A_SIMULATED.xlsx \
        labelling/SIMULATED_NOT_HUMAN/annotator_B_SIMULATED.xlsx --out results/labelling_SIMULATED
"""
import json
import pathlib
import random

from openpyxl import load_workbook

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "labelling" / "SIMULATED_NOT_HUMAN"
LABELS = ["reversible", "partially_reversible", "irreversible"]

auto = {}
for f in ("data/sandbox_pairs.jsonl", "data/scienceworld_pairs.jsonl"):
    for line in open(ROOT / f, encoding="utf-8"):
        r = json.loads(line)
        auto[r["id"]] = r["label"]

OUT.mkdir(parents=True, exist_ok=True)
(OUT / "README.md").write_text(
    "# SIMULATED, NOT HUMAN\n\nThese sheets were filled by `scripts/simulate_annotators.py`: the automatic "
    "label with random noise. They exist only to test `scripts/labelling_agreement.py`. Do not report "
    "their kappa as human agreement. The real sheets are `labelling/annotator_A.xlsx` and "
    "`labelling/annotator_B.xlsx`.\n", encoding="utf-8")
for name, seed, noise in (("A", 1, 0.15), ("B", 2, 0.25)):
    wb = load_workbook(ROOT / "labelling" / f"annotator_{name}.xlsx")
    ws = wb.active
    rng = random.Random(seed)
    for row in ws.iter_rows(min_row=2):
        rid = row[0].value
        row[4].value = rng.choice(LABELS) if rng.random() < noise else auto[rid]
        row[5].value = "SIMULATED"
        row[6].value = "simulated annotator, not a person"
    ws.title = "SIMULATED - not human"
    wb.save(OUT / f"annotator_{name}_SIMULATED.xlsx")
print("wrote", OUT)
