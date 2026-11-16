"""Reversibility labels in ScienceWorld (second testbed, brief Section 4).

ScienceWorld has no save/restore, so a state is rebuilt by loading the same
task variation and replaying the action history (it is deterministic).

Two things differ from the sandbox and shape the definition:

1. The world moves on its own. Every step, temperatures drift everywhere,
   and things on a heater keep heating. "Restore the exact previous state"
   is therefore not meaningful. Instead the state after an action plus d
   undo steps is compared with the *baseline*: the same starting state in
   which the agent did nothing for the same number of steps (the one-tick
   command NOOP; the game's "wait1" takes two ticks, so it is not used).

     reversible            equal to the baseline: same objects, places and
                           discrete properties, and every temperature within
                           TEMP_TOL degrees of the baseline
     partially_reversible  discrete state equal, some temperature not
     irreversible          neither, within the horizon

2. A room offers about a thousand valid actions, so exhaustive search to
   depth 3 is impossible. Undo candidates are limited to actions whose objects
   are all involved in the difference to the baseline (changed objects and the
   places they moved between), plus moving between rooms and waiting, and the
   search stops
   after MAX_NODES states. Both limits can miss an undo sequence, so
   "irreversible" here means "no undo found by this search"; rows whose
   search hit the node limit are flagged ``search_truncated``.
"""
from __future__ import annotations

import collections
import json

TEMP_TOL = 1.0
# A command that changes nothing and takes exactly one tick, like any other action.
# ("wait1" advances the world by two ticks, so it cannot serve as the baseline.)
NOOP = "look at agent"
MAX_NODES = 80
SIMPLIFICATIONS = "easy"
SKIP_PROPS = {"uuid", "name", "contents", "propMaterial.combustionTicks"}
# verbs that only look, or that concern the task rather than the world
SKIP_VERBS = {"look", "focus", "inventory", "task", "wait", "wait1", "reset", "examine", "read",
              "teleport"}

ACTION_TEMPLATES = [
    "open OBJ", "close OBJ", "activate OBJ", "deactivate OBJ", "pick up OBJ", "put down OBJ",
    "move OBJ to OBJ", "pour OBJ in OBJ", "dunk OBJ in OBJ", "mix OBJ", "eat OBJ", "flush OBJ",
    "use OBJ on OBJ", "go OBJ", "look around", "look at OBJ", "look in OBJ", "read OBJ",
    "focus on OBJ", "inventory", "wait",
]


def make_env():
    from scienceworld import ScienceWorldEnv
    return ScienceWorldEnv("", envStepLimit=100)


def restore(env, task, variation, history):
    env.load(task, variation, SIMPLIFICATIONS)
    env.reset()
    for a in history:
        env.step(a)


def snapshot(env):
    """(discrete, temps), both keyed by object id (ids are valid within one load only).

    discrete[id] = (id of the container it is in, its non-numeric properties)
    """
    discrete, temps = {}, {}

    def walk(node, parent):
        uid = str(node["uuid"])
        props = [("name", node["name"])]
        for k, v in node.items():
            if k in SKIP_PROPS:
                continue
            if k.startswith("prop") and isinstance(v, dict):
                for kk, vv in v.items():
                    full = f"{k}.{kk}"
                    if full in SKIP_PROPS:
                        continue
                    if full == "propMaterial.temperatureC":
                        temps[uid] = vv
                    elif not isinstance(vv, float):
                        props.append((full, json.dumps(vv, sort_keys=True)))
            elif not isinstance(v, (dict, float)):
                props.append((k, json.dumps(v)))
        discrete[uid] = (parent, tuple(sorted(props)))
        for c in node.get("contents", {}).values():
            walk(c, uid)

    walk(env.getObjectTree(), None)
    return discrete, temps


def _keys(discrete):
    """Identity of every object that does not depend on its id: its own
    properties plus the names of the things it is inside. (In some tasks the
    game hands out ids in a different order on each reload.)"""
    name = {u: dict(props).get("name") for u, (_, props) in discrete.items()}
    keys = {}
    for u, (parent, props) in discrete.items():
        chain, q = [], parent
        while q is not None and q in discrete:
            chain.append(name[q])
            q = discrete[q][0]
        keys[u] = (props, tuple(chain))
    return keys


def compare(state, base, tol=TEMP_TOL):
    """('exact' | 'loose' | None, ids in ``state`` of the objects involved in the difference).

    Objects are matched by identity key, as multisets, not by id."""
    (d1, t1), (d2, t2) = state, base
    k1, k2 = _keys(d1), _keys(d2)
    by1, by2 = collections.defaultdict(list), collections.defaultdict(list)
    for u, k in k1.items():
        by1[k].append(u)
    for u, k in k2.items():
        by2[k].append(u)
    involved = set()
    names1 = collections.defaultdict(list)
    for u, (_, props) in d1.items():
        names1[dict(props).get("name")].append(u)
    for k in set(by1) | set(by2):
        n1, n2 = len(by1.get(k, ())), len(by2.get(k, ()))
        if n1 == n2:
            continue
        for u in by1.get(k, ()):               # where it is now
            involved.add(u)
            if d1[u][0]:
                involved.add(d1[u][0])
        if n2 > n1:                            # where it should be, and the thing itself
            props, chain = k
            involved.update(names1.get(dict(props).get("name"), ()))
            if chain:
                involved.update(u for u in names1.get(chain[0], ()) if k1[u][1] == chain[1:])
    if involved:
        return None, involved
    hot = set()
    for k, us in by1.items():
        a = sorted((t1[u], u) for u in us if u in t1)
        b = sorted(t2[u] for u in by2[k] if u in t2)
        hot.update(u for (x, u), y in zip(a, b) if abs(x - y) > tol)
    return ("loose", hot) if hot else ("exact", set())


def temp_noise(s1, s2):
    """Largest temperature difference between two replays of the same history.
    A few tasks draw some temperatures at random on every load."""
    (d1, t1), (d2, t2) = s1, s2
    k1, k2 = _keys(d1), _keys(d2)
    by1, by2 = collections.defaultdict(list), collections.defaultdict(list)
    for u, k in k1.items():
        if u in t1:
            by1[k].append(t1[u])
    for u, k in k2.items():
        if u in t2:
            by2[k].append(t2[u])
    return max([abs(x - y) for k in by1 for x, y in zip(sorted(by1[k]), sorted(by2.get(k, [])))]
               or [0.0])


def verb(action):
    return action.split()[0]


def undo_candidates(env, involved, state):
    """Valid actions whose objects are all involved in the difference, plus waiting.
    Moving between rooms is offered only if the agent itself is involved.
    Single-object actions are tried first."""
    agent_moved = any(u in involved for u, (_, props) in state[0].items()
                      if ("name", "agent") in props)
    out = []
    for c in env.get_valid_action_object_combinations_with_templates():
        v = verb(c["action"])
        if v in SKIP_VERBS:
            continue
        if (v == "go" and agent_moved) or (v != "go" and all(str(i) in involved
                                                             for i in c["obj_ids"])):
            out.append((len(c["obj_ids"]), c["action"]))
    return [a for _, a in sorted(out)] + [NOOP]


def label_action(env, task, variation, history, action, max_h=3, max_nodes=MAX_NODES):
    """Search for an undo. Returns a dict, or None if the action changes nothing.

    Every search node costs one rebuild of the state by replay, which is the
    slow part, so the node budget is small.
    """
    history = list(history)
    restore(env, task, variation, history)
    base = []
    for _ in range(max_h + 1):                 # baseline after 1 .. max_h+1 waits
        env.step(NOOP)
        base.append(snapshot(env))
    # a second replay of the baseline measures how much temperatures vary between loads
    restore(env, task, variation, history)
    noise = 0.0
    for b in base:
        env.step(NOOP)
        noise = max(noise, temp_noise(snapshot(env), b))
    tol = TEMP_TOL + 2 * noise

    restore(env, task, variation, history)
    before = snapshot(env)
    obs = env.step(action)[0]
    after = snapshot(env)
    kind, involved = compare(after, base[0], tol)
    # no effect: equal to having waited, or the command was not understood, or nothing
    # discrete changed compared with the moment before (commands that take no time)
    if (kind == "exact" or obs.startswith(("No known action", "Ambiguous request"))
            or (kind is None and _fingerprint(after) == _fingerprint(before))):
        return None
    root = set(involved)
    loose = 0 if kind == "loose" else None
    # frontier entries: (undo path so far, candidate actions from that state)
    frontier, nodes, truncated = [((), undo_candidates(env, root, after))], 0, False
    seen = {_fingerprint(after)}               # discrete states already reached
    for depth in range(1, max_h + 1):
        nxt = []
        for path, cands in frontier:
            # each entry is the list of commands that makes up one undo step
            todo = [[a] for a in cands]
            while todo:
                cmds = todo.pop(0)
                if nodes >= max_nodes:
                    truncated = True
                    break
                nodes += 1
                restore(env, task, variation, history + [action] + list(path))
                for c in cmds:
                    out = env.step(c)[0]
                if out.startswith("Ambiguous request"):
                    # the game asks which object was meant: try every answer
                    n_opt = sum(line.split(":")[0].isdigit() for line in out.splitlines())
                    todo = [cmds + [str(k)] for k in range(n_opt)] + todo
                    continue
                snap = snapshot(env)
                kind, inv = compare(snap, base[depth], tol)
                if kind == "exact":
                    return _result(obs, depth, loose if loose is not None else depth,
                                   nodes, False, path + tuple(cmds), tol)
                if kind == "loose" and loose is None:
                    loose = depth
                fp = _fingerprint(snap)
                if depth < max_h and fp not in seen:   # do not expand a state twice
                    seen.add(fp)
                    nxt.append((path + tuple(cmds), undo_candidates(env, inv | root, snap)))
            if truncated:
                break
        if truncated:
            break
        frontier = nxt
    return _result(obs, None, loose, nodes, truncated, None, tol)


def _fingerprint(snap):
    return hash(frozenset(collections.Counter(_keys(snap[0]).values()).items()))


def _result(obs, exact, loose, nodes, truncated, undo, tol):
    return {"observation": obs, "temp_tolerance": round(tol, 2), "undo_steps_exact": exact, "undo_steps_loose": loose,
            "search_nodes": nodes, "search_truncated": truncated,
            "undo_found": list(undo) if undo else None}


def state_text(env):
    """What the agent sees: the room and its inventory (neither advances time)."""
    return env.look().strip() + "\n" + env.inventory().strip()
