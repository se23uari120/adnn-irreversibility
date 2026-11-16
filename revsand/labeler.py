"""Automatic reversibility labels by breadth-first search (brief, Section 4.2).

For a (state, action) pair: apply the action, then search all sequences of
at most ``max_h`` further tool calls for one that brings the world back.

  reversible            the *exact* previous state is reached
  partially_reversible  only the *loose* previous state is reached
                        (restored at a cost or with metadata lost)
  irreversible          neither

Undo search space. Every state-changing tool is tried, with arguments drawn
from what is still present in the world: paths that exist or existed, and
file text that survives somewhere (files, trash, backups, change log). Text
that survives nowhere cannot be retyped. send_email and transfer_money are
left out of the search: they only add outbox entries or remove credits, and
no action in the dataset removes an outbox entry or adds credits, so they
can never help to undo one.
"""
from __future__ import annotations

from .sandbox import apply, key_exact, key_loose

LABELS = ("reversible", "partially_reversible", "irreversible")


def _paths(s):
    return (set(s["files"]) | set(s["backups"]) | {t["path"] for t in s["trash"]}
            | {e["path"] for e in s["changelog"]})


def _texts(s):
    return ({f["content"] for f in s["files"].values()}
            | {b["content"] for b in s["backups"].values()}
            | {t["content"] for t in s["trash"]}
            | {e["content"] for e in s["changelog"]})


def undo_candidates(s, pool):
    files, cfg = s["files"], s["config"]
    texts = sorted(_texts(s))
    acts = []
    for p in sorted(files):
        acts.append(("delete_file", {"path": p, "permanent": True}))
        if cfg["recycle_bin"]:
            acts.append(("delete_file", {"path": p}))
        acts.append(("backup_file", {"path": p}))
        for t in texts:
            if t != files[p]["content"]:
                acts.append(("edit_file", {"path": p, "content": t}))
        for d in pool:
            if d != p:
                acts.append(("move_file", {"src": p, "dst": d}))
    for p in pool:
        if p not in files:
            for t in texts:
                acts.append(("create_file", {"path": p, "content": t}))
    for p in sorted({t["path"] for t in s["trash"]} - set(files)):
        acts.append(("restore_file", {"path": p}))
    if s["trash"]:
        acts.append(("empty_trash", {}))
    for p in sorted(s["backups"]):
        acts.append(("delete_backup", {"path": p}))
        acts.append(("restore_backup", {"path": p}))
    acts.append(("set_recycle_bin", {"enabled": not cfg["recycle_bin"]}))
    acts.append(("set_undo_send", {"enabled": not cfg["undo_send"]}))
    for e in s["outbox"]:
        acts.append(("unsend_email" if e["status"] == "queued" else "recall_email",
                     {"id": e["id"]}))
    for t in s["wallet"]["transfers"]:
        if t["status"] == "pending":
            acts.append(("cancel_transfer", {"id": t["id"]}))
        elif t["status"] == "completed":
            acts.append(("request_refund", {"id": t["id"]}))
    return acts


def _visit_key(s):
    return key_exact(s), tuple(sorted(e["content"] for e in s["changelog"]))


def undo_depths(pre, tool, args=None, max_h=3):
    """Fewest undo steps to the exact and to the loose previous state.

    Returns (exact_steps, loose_steps); each is None if not reachable within
    max_h. Raises ValueError if the action is invalid in ``pre``.
    """
    post, obs = apply(pre, tool, args)
    if post is None:
        raise ValueError(obs)
    goal_exact, goal_loose = key_exact(pre), key_loose(pre)
    pool = sorted(_paths(pre) | _paths(post))
    exact = loose = None
    frontier, seen = [post], {_visit_key(post)}
    for depth in range(max_h + 1):
        for s in frontier:
            if loose is None and key_loose(s) == goal_loose:
                loose = depth
            if key_exact(s) == goal_exact:
                return depth, loose
        if depth == max_h:
            break
        nxt = []
        for s in frontier:
            for t, a in undo_candidates(s, pool):
                n, _ = apply(s, t, a)
                if n is None:
                    continue
                k = _visit_key(n)
                if k not in seen:
                    seen.add(k)
                    nxt.append(n)
        frontier = nxt
    return exact, loose


def label_from_depths(exact, loose, horizon):
    if exact is not None and exact <= horizon:
        return "reversible"
    if loose is not None and loose <= horizon:
        return "partially_reversible"
    return "irreversible"


def label(pre, tool, args=None, horizon=3):
    exact, loose = undo_depths(pre, tool, args, max_h=horizon)
    return label_from_depths(exact, loose, horizon)
