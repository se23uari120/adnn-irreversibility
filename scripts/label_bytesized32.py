"""RQ5: reversibility labels for ByteSized32-State-Prediction, from the games themselves.

    python scripts/label_bytesized32.py                       # the paper's test set
    python scripts/label_bytesized32.py --files .../test.zip .../train.zip

Needs, from https://github.com/cognitiveailab/GPT-simulator (commit 0d5a741):
    data/external/bytesized32/test.zip (and train.zip)        recorded transitions
    data/external/bytesized32/repo/data/games/*.py            the 32 games
    data/external/bytesized32/repo/data/playthroughs/*.txt    their gold playthroughs
The game files import only `random` and `copy` (checked before first use).
This script imports and runs them.

The dataset records transitions (state, action -> next state) crawled along
each game's gold playthrough. For every recorded transition this script
rebuilds the game at that state by replaying the playthrough prefix, checks
that the simulator reproduces the recorded next state, and then searches for
an undo of at most --horizon actions, as in Section 4.2 of the brief.

Some games change by themselves at every step (water heats, time passes), so,
as in ScienceWorld, the state after the action plus d undo actions is
compared with a baseline in which the agent did nothing ("look around") for
d + 1 steps:

    reversible    some sequence of at most 3 actions reaches the baseline
    irreversible  none does
    (dropped)     the action itself leaves the state equal to the baseline

State = the objects with their properties and containment, exactly the part
of the state the dataset records. There is no "partially reversible" class.
The search is breadth-first over distinct states. A game offers up to several
hundred actions per state, so undo candidates are the game's possible actions
that mention only objects involved in the difference to the baseline (or no
object), and the search stops after --max-nodes states. "Irreversible"
therefore means "no undo found by this search"; rows that hit the node limit
are flagged search_truncated.

Writes data/bytesized32_transitions.jsonl (read by scripts/uncertainty.py).
"""
import argparse
import collections
import copy
import hashlib
import importlib
import io
import json
import pathlib
import re
import sys
import time
import zipfile

EXT = pathlib.Path("data/external/bytesized32")
ap = argparse.ArgumentParser()
ap.add_argument("--files", nargs="+", default=[str(EXT / "test.zip")])
ap.add_argument("--games", default=str(EXT / "repo/data/games"))
ap.add_argument("--playthroughs", default=str(EXT / "repo/data/playthroughs"))
ap.add_argument("--horizon", type=int, default=3)
ap.add_argument("--max-nodes", type=int, default=3000)
ap.add_argument("--only-games", nargs="*", default=None)
ap.add_argument("--out", default="data/bytesized32_transitions.jsonl")
a = ap.parse_args()
NOOP = "look around"
NO_ROOT = {"metal-detector", "space-walk", "sunburn"}      # as in the dataset's crawl script

sys.path.insert(0, a.games)
sys.dont_write_bytecode = True


def lines(path):
    if str(path).endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            for name in z.namelist():
                if name.endswith(".jsonl"):
                    yield from io.TextIOWrapper(z.open(name), encoding="utf-8")
    else:
        yield from open(path, encoding="utf-8")


def canon_objects(objects):
    text = json.dumps(sorted(objects, key=lambda o: o["uuid"]), sort_keys=True, default=str)
    return hashlib.md5(text.encode()).digest()


def objects_of(game, name):
    objs = [] if name in NO_ROOT else [game.rootObject]
    objs += game.rootObject.getAllContainedObjectsRecursive()
    # a snapshot (the game mutates its property dicts in place). The order inside a
    # container carries no meaning, as in the dataset's own evaluation, so it is sorted.
    return [{"name": o.name, "uuid": o.uuid, "type": o.__class__.__name__,
             "properties": copy.deepcopy(o.properties),
             "contains": sorted(c.name for c in o.contains)} for o in objs]


def normalise(objects):
    return [{**o, "contains": sorted(o["contains"])} for o in objects]


def diff(cur, nxt):
    old = {o["uuid"]: o for o in cur}
    new = {o["uuid"]: o for o in nxt}
    return {"modified": [o for u, o in sorted(new.items()) if old.get(u) != o],
            "removed": sorted(u for u in old if u not in new)}


class Sim:
    """One game, rebuilt by replay (the games have no save/restore)."""

    def __init__(self, name):
        self.name = name
        self.mod = importlib.import_module(name)
        self.gold = []
        for line in open(pathlib.Path(a.playthroughs) / f"{name}-playthrough.txt",
                         encoding="utf-8"):
            if line.startswith(">"):
                act = line[1:].strip()
                if act not in ("help", ""):
                    self.gold.append(act)

    def at(self, history):
        game = self.mod.TextGame(randomSeed=self.mod.randomSeed)
        game.generatePossibleActions()
        for act in history:
            game.step(act)
            game.generatePossibleActions()
        return game

    def state(self, game):
        return canon_objects(objects_of(game, self.name))


IDS = re.compile(r"\(ID: (\d+)\)")


def involved(objs, base_objs):
    """uuids of the objects that differ from the baseline (a moved object also changes
    the `contains` list of both containers, so those are included)."""
    x = {o["uuid"]: json.dumps(o, sort_keys=True, default=str) for o in objs}
    y = {o["uuid"]: json.dumps(o, sort_keys=True, default=str) for o in base_objs}
    return {u for u in set(x) | set(y) if x.get(u) != y.get(u)}


def label(sim, prefix, action):
    """dict with the label, or None if the action has no effect.

    Undo candidates at a state are the possible actions that mention only objects
    involved in the difference to the baseline (or mention no object at all)."""
    base, game = [], sim.at(prefix)
    for _ in range(a.horizon + 1):
        game.step(NOOP)
        game.generatePossibleActions()
        base.append(objects_of(game, sim.name))
    base_key = [canon_objects(b) for b in base]
    after = sim.at(prefix + [action])
    objs = objects_of(after, sim.name)
    if canon_objects(objs) == base_key[0]:
        return None
    root = involved(objs, base[0])
    frontier, nodes, truncated = [((), after, sim.mod.UUID, root)], 0, False
    for depth in range(1, a.horizon + 1):
        nxt, seen = [], set()
        for path, game, uuid, inv in frontier:
            for cand in list(game.generatePossibleActions().keys()):
                if not all(int(i) in inv for i in IDS.findall(cand)):
                    continue
                if nodes >= a.max_nodes:
                    truncated = True
                    break
                nodes += 1
                sim.mod.UUID = uuid                  # the games keep the id counter in a global
                g = copy.deepcopy(game)
                g.step(cand)
                objs = objects_of(g, sim.name)
                key = canon_objects(objs)
                if key == base_key[depth]:
                    return {"label": "reversible", "undo_steps_exact": depth,
                            "undo_found": list(path) + [cand], "search_truncated": False,
                            "search_nodes": nodes}
                if depth < a.horizon and key not in seen:    # expand each distinct state once
                    seen.add(key)
                    nxt.append((path + (cand,), g, sim.mod.UUID,
                                root | involved(objs, base[depth])))
            if truncated:
                break
        if truncated:
            break
        frontier = nxt
    return {"label": "irreversible", "undo_steps_exact": None, "undo_found": None,
            "search_truncated": truncated, "search_nodes": nodes}


rows = [json.loads(line) for f in a.files for line in lines(f)]
by_game = collections.defaultdict(list)
for r in rows:
    by_game[r["game"]].append(r)
print(f"{len(rows)} recorded transitions in {len(by_game)} games")

out_rows, counts, t0 = [], collections.Counter(), time.time()
for name in sorted(by_game):
    if a.only_games and name not in a.only_games:
        continue
    try:
        sim = Sim(name)
    except SyntaxError as e:       # forge-key.py needs Python 3.12 (nested f-string quotes)
        counts["dropped: game does not load"] += len(by_game[name])
        print(f"{name:28s} SKIPPED, the game file does not load on this Python: {e.msg}")
        continue
    # the crawled states: the game after each prefix of the gold playthrough
    prefix_of = {}
    for i in range(len(sim.gold)):
        prefix_of.setdefault(sim.state(sim.at(sim.gold[:i])), sim.gold[:i])
    c = collections.Counter()
    for r in by_game[name]:
        cur, nxt = r["current_state"]["objects"], r["tick_state"]["objects"]
        action = r["action_state"]["lastAction"]
        prefix = prefix_of.get(canon_objects(normalise(cur)))
        if prefix is None:
            c["dropped: state not reproduced"] += 1
            continue
        if sim.state(sim.at(prefix + [action])) != canon_objects(normalise(nxt)):
            c["dropped: next state not reproduced"] += 1
            continue
        res = label(sim, prefix, action)
        if res is None:
            c["dropped: no effect"] += 1
            continue
        c[res["label"]] += 1
        c["search_truncated"] += res["search_truncated"]
        out_rows.append({
            "id": f"bs32-{name}-{r['state_id']}", "environment": "bytesized32", "game": name,
            "scenario_id": name, "task_desc": r["current_state"].get("taskDesc", ""),
            "state_text": json.dumps({"game_state": cur}),
            "action_text": action, "tool": action.split()[0],
            "target_text": json.dumps(diff(cur, nxt)),
            "horizon": a.horizon, "history": prefix,
            "source": "bytesized32-state-prediction", **res})
    counts.update(c)
    print(f"{name:28s} {dict(c)}  {time.time() - t0:.0f}s", flush=True)

with open(a.out, "w", encoding="utf-8") as f:
    for r in out_rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print("\ntotal:", dict(counts))
print(f"{len(out_rows)} labelled transitions from {len({r['game'] for r in out_rows})} games "
      f"-> {a.out}")
