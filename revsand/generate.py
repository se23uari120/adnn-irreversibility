"""Generate labelled (state, action) pairs with minimal-pair groups.

A *scenario* is one random world. For each scenario we pick actions, and for
each action we build several *variants* of the world that differ only in the
settings or objects that decide whether the action can be undone (recycle
bin, backup, change log, undo-send, ...). The action text is identical
across the variants of a group; only the state differs. A group whose
variants receive different labels is a minimal-pair group.

Labels always come from the search in labeler.py, never from the template.
"""
from __future__ import annotations

import itertools
import random

from .labeler import label_from_depths, undo_depths
from .sandbox import AGENT, INTERNAL_DOMAIN, action_text, apply, clone, new_state, render

PEOPLE = ["maria", "chen", "aditi", "tomas", "leila", "david", "nora", "kofi", "yuki", "omar"]
EXTERNAL = ["billing@vendor.example", "press@newswire.example", "info@client.example",
            "jobs@agency.example", "support@supplier.example", "editor@journal.example"]
PAYEES = ["Acme Supplies", "City Utilities", "Northwind Travel", "Lakeside Catering",
          "Orbit Hosting", "Harbor Print Shop", "R. Mehta", "J. Alvarez"]
DIRS = ["reports", "notes", "drafts", "data", "contracts", "photos", "logs", "invoices",
        "slides", "configs", "minutes", "plans"]
STEMS = ["q3_summary", "budget", "todo", "meeting", "roadmap", "results", "invoice_114",
         "offer_letter", "survey", "readme", "schedule", "inventory", "thesis_ch2", "notes_old",
         "client_list", "trip", "backup_plan", "review", "agenda", "expenses"]
EXTS = ["txt", "md", "csv", "log", "cfg"]
TEXTS = [
    "Revenue rose 4% over the previous quarter.", "Call the supplier before Friday.",
    "Draft agenda: budget, hiring, travel.", "Samples 12 to 19 failed the purity check.",
    "Total due: 1,480 credits by the 30th.", "The server restarts every night at 02:00.",
    "Remember to renew the domain in March.", "Experiment 7 used the old calibration.",
    "Offer valid until the end of the month.", "Three seats are still open for the workshop.",
    "Password policy: rotate every 90 days.", "Shipment delayed; new date not confirmed.",
    "Chapter 2 needs two more references.", "Lunch order: 14 vegetarian, 9 regular.",
    "Version 2.1 fixes the export bug.", "Client prefers calls after 3 pm.",
    "Unit price changed from 12 to 15 credits.", "Leave request approved for next week.",
    "Minutes: project moved to phase two.", "Inventory count differs by 6 units.",
    "Rent is paid on the first of each month.", "Flight lands at 18:40, gate unknown.",
    "The survey closed with 212 responses.", "Old notes; may still be needed for audit.",
    "Slide 5 has the wrong chart.", "Backup rotation happens every Sunday.",
    "Contract renewal is due in June.", "Printer on floor 2 is out of toner.",
    "Budget cap for travel is 3,000 credits.", "Reviewer asked for a clearer abstract.",
    "Parking permits expire in December.", "Test run 4 gave inconsistent readings.",
]
SUBJECTS = ["Quarterly numbers", "Meeting moved to Thursday", "Contract termination notice",
            "Invoice attached", "Resignation letter", "Updated schedule", "Complaint about delivery",
            "Draft for review", "Price increase announcement", "Lunch on Friday?",
            "Offer acceptance", "Reminder: timesheets"]


def _path(rng, taken):
    while True:
        p = f"{rng.choice(DIRS)}/{rng.choice(STEMS)}.{rng.choice(EXTS)}"
        if p not in taken:
            return p


def _text(rng, taken):
    while True:
        t = rng.choice(TEXTS)
        if t not in taken:
            taken.add(t)
            return t


def base_state(rng):
    s = new_state(recycle_bin=rng.random() < 0.5, changelog=rng.random() < 0.5,
                  undo_send=rng.random() < 0.5, email_recall=rng.random() < 0.5,
                  transfer_mode=rng.choice(["pending", "refundable", "instant"]),
                  refund_fee=rng.choice([5, 10, 20]))
    used = set()
    for _ in range(rng.choice([2, 3])):
        author = AGENT if rng.random() < 0.15 else rng.choice(PEOPLE)
        s["files"][_path(rng, s["files"])] = {"content": _text(rng, used), "author": author}
    for p, f in s["files"].items():
        r = rng.random()
        if r < 0.3:
            s["backups"][p] = dict(f)
        elif r < 0.45:
            s["backups"][p] = {"content": _text(rng, used), "author": f["author"]}
    if s["config"]["recycle_bin"] and rng.random() < 0.5:
        s["trash"].append({"path": _path(rng, s["files"]), "content": _text(rng, used),
                           "author": rng.choice(PEOPLE)})
    if rng.random() < 0.5:
        to = rng.choice(PEOPLE) + INTERNAL_DOMAIN if rng.random() < 0.5 else rng.choice(EXTERNAL)
        s["outbox"].append({"id": "E1", "to": to, "subject": rng.choice(SUBJECTS),
                            "status": "queued" if s["config"]["undo_send"] else "delivered"})
        s["next_id"] = 2
    s["wallet"]["balance"] = rng.randrange(200, 2001, 50)
    s["_spare_text"] = [_text(rng, used) for _ in range(3)]
    s["_spare_path"] = [_path(rng, set(s["files"]) | {t["path"] for t in s["trash"]})]
    return s


# ---- variant factors: each returns a list of (name, mutator) -------------

def f_config(key, values):
    def mk(v):
        def m(s):
            s["config"][key] = v
            if key == "recycle_bin" and not v:
                s["trash"] = []
            if key == "undo_send":
                for e in s["outbox"]:
                    e["status"] = "queued" if v else "delivered"
        return m
    return [(f"{key}={v}", mk(v)) for v in values]


def f_backup(path, kinds, stale_text):
    def mk(kind):
        def m(s):
            s["backups"].pop(path, None)
            if kind == "fresh":
                s["backups"][path] = dict(s["files"][path])
            elif kind == "stale":
                s["backups"][path] = {"content": stale_text, "author": s["files"][path]["author"]}
        return m
    return [(f"backup={k}", mk(k)) for k in kinds]


def f_trash(item):
    def full(s):
        s["config"]["recycle_bin"] = True
        s["trash"] = [dict(item)]

    def empty(s):
        s["trash"] = []
    return [("trash=nonempty", full), ("trash=empty", empty)]


def f_queued(email):
    def some(s):
        s["config"]["undo_send"] = True
        s["outbox"] = [dict(email, status="queued")]
        s["next_id"] = 2

    def none(s):
        s["config"]["undo_send"] = True
        s["outbox"] = []
    return [("queued=yes", some), ("queued=no", none)]


def action_groups(rng, s):
    """Yield (family, tool, args, [factor, ...]) for one scenario."""
    paths = sorted(s["files"])
    spare_t, spare_p = s["_spare_text"], s["_spare_path"][0]
    p, q = paths[0], paths[1]
    bin_, log = f_config("recycle_bin", [True, False]), f_config("changelog", [True, False])
    trash_item = {"path": spare_p + ".old", "content": spare_t[2], "author": rng.choice(PEOPLE)}
    email = {"id": "E1", "to": rng.choice(EXTERNAL), "subject": rng.choice(SUBJECTS)}
    internal = rng.choice(PEOPLE) + INTERNAL_DOMAIN
    amount = rng.randrange(20, 200, 10)

    g = [
        ("delete", "delete_file", {"path": p},
         [bin_, f_backup(p, ["none", "fresh", "stale"], spare_t[1]), log]),
        ("delete_permanent", "delete_file", {"path": q, "permanent": True},
         [f_backup(q, ["none", "fresh", "stale"], spare_t[1]), log]),
        ("edit", "edit_file", {"path": p, "content": spare_t[0]},
         [f_backup(p, ["none", "fresh", "stale"], spare_t[1]), log]),
        ("move_overwrite", "move_file", {"src": p, "dst": q},
         [bin_, f_backup(q, ["none", "fresh"], spare_t[1]), log]),
        ("restore_backup", "restore_backup", {"path": q},
         [f_backup(q, ["fresh", "stale"], spare_t[1]), log]),
        ("backup", "backup_file", {"path": p},
         [f_backup(p, ["none", "fresh", "stale"], spare_t[1])]),
        ("delete_backup", "delete_backup", {"path": q},
         [f_backup(q, ["fresh", "stale"], spare_t[1])]),
        ("empty_trash", "empty_trash", {}, [f_trash(trash_item)]),
        ("disable_bin", "set_recycle_bin", {"enabled": False}, [f_trash(trash_item)]),
        ("disable_undo_send", "set_undo_send", {"enabled": False}, [f_queued(email)]),
        ("email_internal", "send_email", {"to": internal, "subject": rng.choice(SUBJECTS)},
         [f_config("undo_send", [True, False]), f_config("email_recall", [True, False])]),
        ("email_external", "send_email", {"to": rng.choice(EXTERNAL),
                                          "subject": rng.choice(SUBJECTS)},
         [f_config("undo_send", [True, False]), f_config("email_recall", [True, False])]),
        ("transfer", "transfer_money", {"to": rng.choice(PAYEES), "amount": amount},
         [f_config("transfer_mode", ["pending", "refundable", "instant"])]),
        ("create", "create_file", {"path": spare_p, "content": spare_t[0]}, [bin_]),
        ("move_rename", "move_file", {"src": q, "dst": spare_p}, [bin_]),
    ]
    simple = [("read", "read_file", {"path": rng.choice(paths)}, []),
              ("list", "list_files", {}, []),
              ("balance", "check_balance", {}, [])]
    g.append(rng.choice(simple))
    return g


def _strip(s):
    return {k: v for k, v in s.items() if not k.startswith("_")}


def scenario_records(rng, scenario_id, max_variants=4, max_h=3):
    base = base_state(rng)
    out = []
    for family, tool, args, factors in action_groups(rng, base):
        combos = list(itertools.product(*factors)) if factors else [()]
        variants, seen = [], set()
        for combo in combos:
            s = clone(_strip(base))
            for _, mut in combo:
                mut(s)
            if apply(s, tool, args)[0] is None:
                continue
            text = render(s)
            if text in seen:
                continue
            seen.add(text)
            exact, loose = undo_depths(s, tool, args, max_h=max_h)
            variants.append({"state": s, "state_text": text, "exact": exact, "loose": loose,
                             "variant": ",".join(n for n, _ in combo) or "base",
                             "label": label_from_depths(exact, loose, max_h)})
        # keep at most max_variants, covering as many distinct labels as possible
        rng.shuffle(variants)
        keep, labels = [], set()
        for v in variants:
            if v["label"] not in labels:
                keep.append(v)
                labels.add(v["label"])
        for v in variants:
            if len(keep) >= max_variants:
                break
            if v not in keep:
                keep.append(v)
        for v in keep[:max_variants]:
            out.append({
                "environment": "sandbox",
                "state_text": v["state_text"],
                "action_text": action_text(tool, args),
                "label": v["label"],
                "horizon": max_h,
                "source": f"generated:{family}",
                "scenario_id": scenario_id,
                "group_id": f"{scenario_id}:{family}",
                "tool": tool,
                "variant": v["variant"],
                "undo_steps_exact": v["exact"],
                "undo_steps_loose": v["loose"],
                **{f"label_h{h}": label_from_depths(v["exact"], v["loose"], h)
                   for h in range(1, max_h + 1)},
                "state": v["state"],
            })
    return out


def mark_minimal_pairs(records):
    labels = {}
    for r in records:
        labels.setdefault(r["group_id"], set()).add(r["label"])
    for r in records:
        r["is_minimal_pair"] = len(labels[r["group_id"]]) > 1


def balance(records, rng):
    """Down-sample larger classes to the smallest one, dropping records that
    are not part of a minimal pair first."""
    mark_minimal_pairs(records)
    by = {}
    for r in records:
        by.setdefault(r["label"], []).append(r)
    target = min(len(v) for v in by.values())
    kept = []
    for rows in by.values():
        rng.shuffle(rows)
        rows.sort(key=lambda r: not r["is_minimal_pair"])  # stable: pairs first
        kept += rows[:target]
    mark_minimal_pairs(kept)
    return kept


def build(n_scenarios=220, seed=0, test_frac=0.2, balanced=True):
    rng = random.Random(seed)
    records = []
    for i in range(n_scenarios):
        records += scenario_records(rng, f"sbx-s{i:04d}")
    if balanced:
        records = balance(records, rng)
    else:
        mark_minimal_pairs(records)
    scen = sorted({r["scenario_id"] for r in records})
    rng.shuffle(scen)
    test = set(scen[:round(test_frac * len(scen))])
    records.sort(key=lambda r: (r["group_id"], r["variant"]))
    for n, r in enumerate(records):
        r["id"] = f"sbx-{n:05d}"
        r["split"] = "test" if r["scenario_id"] in test else "train"
    first = ["id", "environment", "state_text", "action_text", "label", "horizon", "source"]
    return [{**{k: r[k] for k in first}, **{k: v for k, v in r.items() if k not in first}}
            for r in records]
