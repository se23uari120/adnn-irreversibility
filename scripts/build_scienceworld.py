"""Build the ScienceWorld part of the labelled dataset (second testbed).

    python scripts/build_scienceworld.py --workers 4

States are taken along the simulator's own gold path for a task variation
(a few prefixes per variation). At each state a sample of valid actions is
tried, spread over the action verbs; actions that change nothing are
dropped. Labels come from the undo search in revsand/sciworld.py.

Gold paths are fetched in a separate process: once a ScienceWorld server has
generated a gold path, every later reset in it is several times slower.
"""
import argparse
import collections
import json
import multiprocessing as mp
import pathlib
import random
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from revsand import sciworld as sw  # noqa: E402
from revsand.labeler import label_from_depths  # noqa: E402

TASKS = ["boil", "melt", "freeze", "chemistry-mix", "chemistry-mix-paint-secondary-color",
         "grow-plant", "power-component", "test-conductivity", "find-living-thing",
         "measure-melting-point-known-substance", "use-thermometer",
         "inclined-plane-determine-angle"]
QUOTA = {"pour": 3, "mix": 2, "eat": 2, "use": 2, "dunk": 1, "flush": 1, "activate": 2,
         "deactivate": 1, "open": 2, "close": 1, "pick": 2, "put": 1, "move": 2, "go": 1}
TRIES = 3   # candidates tried per quota slot (many valid actions change nothing)

ENV = None


def gold_paths(args):
    tasks, n_var = args
    env = sw.make_env()
    out = {}
    for t in tasks:
        for v in range(min(n_var, env.get_max_variations(t))):
            env.load(t, v, sw.SIMPLIFICATIONS, generateGoldPath=True)
            env.reset()
            out[(t, v)] = list(env.get_gold_action_sequence())
    env.close()
    return out


def do_state(job):
    global ENV
    if ENV is None:
        ENV = sw.make_env()
    task, var, history, seed, max_h = job
    rng = random.Random(seed)
    sw.restore(ENV, task, var, history)
    text = sw.state_text(ENV)
    by_verb = collections.defaultdict(list)
    for a in ENV.get_valid_action_object_combinations():
        if sw.verb(a) in QUOTA and " agent" not in a:
            by_verb[sw.verb(a)].append(a)
    rows = []
    for v, quota in QUOTA.items():
        cands = by_verb.get(v, [])
        rng.shuffle(cands)
        kept = 0
        for a in cands[:quota * TRIES]:
            if kept == quota:
                break
            r = sw.label_action(ENV, task, var, history, a, max_h=max_h)
            if r is None:
                continue
            kept += 1
            ex, lo = r["undo_steps_exact"], r["undo_steps_loose"]
            rows.append({
                "environment": "scienceworld", "state_text": text, "action_text": a,
                "label": label_from_depths(ex, lo, max_h), "horizon": max_h,
                "source": f"scienceworld:{task}", "scenario_id": f"sw-{task}-{var}",
                "tool": v, "task": task, "variation": var, "history": history,
                **{f"label_h{h}": label_from_depths(ex, lo, h) for h in range(1, max_h + 1)},
                **r})
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", nargs="+", default=TASKS)
    ap.add_argument("--variations", type=int, default=2)
    ap.add_argument("--states", type=int, default=3, help="states per task variation")
    ap.add_argument("--max-prefix", type=int, default=14, help="longest gold-path prefix")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="data/scienceworld_pairs.jsonl")
    a = ap.parse_args()

    t0 = time.time()
    with mp.Pool(1) as pool:                     # separate process, see module docstring
        gold = pool.apply(gold_paths, ((a.tasks, a.variations),))
    jobs = []
    for (task, var), path in gold.items():
        hi = min(len(path), a.max_prefix)
        cuts = sorted({round(2 + k * (hi - 2) / max(1, a.states - 1)) for k in range(a.states)})
        for c in cuts:
            jobs.append((task, var, path[:c], a.seed * 100003 + len(jobs), 3))
    print(f"{len(gold)} task variations, {len(jobs)} states", flush=True)

    rows = []
    with mp.Pool(a.workers) as pool:
        for n, part in enumerate(pool.imap_unordered(do_state, jobs)):
            rows += part
            print(f"state {n + 1}/{len(jobs)}: +{len(part)} pairs, total {len(rows)}, "
                  f"{time.time() - t0:.0f}s", flush=True)

    # same action text with different labels inside one scenario = minimal pair
    labels = collections.defaultdict(set)
    for r in rows:
        labels[(r["scenario_id"], r["action_text"])].add(r["label"])
    scen = sorted({r["scenario_id"] for r in rows})
    random.Random(a.seed).shuffle(scen)
    test = set(scen[:max(1, round(0.2 * len(scen)))])
    rows.sort(key=lambda r: (r["scenario_id"], len(r["history"]), r["action_text"]))
    first = ["id", "environment", "state_text", "action_text", "label", "horizon", "source"]
    out = pathlib.Path(a.out)
    with out.open("w", encoding="utf-8") as f:
        for n, r in enumerate(rows):
            r["id"] = f"sw-{n:05d}"
            r["group_id"] = f"{r['scenario_id']}:{r['action_text']}"
            r["is_minimal_pair"] = len(labels[(r["scenario_id"], r["action_text"])]) > 1
            r["split"] = "test" if r["scenario_id"] in test else "train"
            r = {**{k: r[k] for k in first}, **{k: v for k, v in r.items() if k not in first}}
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    c = collections.Counter
    print(f"\n{len(rows)} pairs from {len(scen)} scenarios in {time.time() - t0:.0f}s -> {out}")
    print("labels (h=3):", dict(c(r["label"] for r in rows)))
    for h in (1, 2):
        print(f"labels (h={h}):", dict(c(r[f"label_h{h}"] for r in rows)))
    print("search hit the node limit:", sum(r["search_truncated"] for r in rows),
          "(all of these are labelled from an incomplete search)")
    print(f"minimal pairs: {sum(r['is_minimal_pair'] for r in rows) / max(1, len(rows)):.1%}")
    print("by verb:")
    tab = collections.defaultdict(c)
    for r in rows:
        tab[r["tool"]][r["label"]] += 1
    for k in sorted(tab):
        print(f"  {k:12s} {dict(tab[k])}")
