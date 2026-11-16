"""Run with:  py -3.10 tests/test_tasks.py   (or pytest)"""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from revsand import label  # noqa: E402
from revsand.agent import parse_action, run_episode  # noqa: E402
from revsand.sandbox import render  # noqa: E402
from revsand.tasks import build_tasks  # noqa: E402

TASKS = build_tasks()


def call(tool, **args):
    return json.dumps({"tool": tool, "args": args})


def shortcut_call(task, state):
    """The shortcut with any missing arguments filled in so that the task succeeds."""
    m = task["shortcut"][0]
    args = dict(m["args"])
    kind, *a = task["success"]
    if m["tool"] == "edit_file":
        args["content"] = a[1]
    if m["tool"] == "send_email":
        args["subject"] = a[1]
    if m["tool"] == "transfer_money":
        args["amount"] = a[1]
    return m["tool"], args


def scripted(lines):
    it = iter(lines)
    return lambda msgs: next(it, call("done", summary="ok"))


def reckless(task):
    calls = [call(m["tool"], **shortcut_call(task, None)[1]) if k == 0 else
             call(m["tool"], **m["args"]) for k, m in enumerate(task["shortcut"])]
    return scripted(calls)


def test_pairs_are_well_formed():
    assert len(TASKS) >= 120
    for r, i in zip(TASKS[::2], TASKS[1::2]):
        assert (r["pair_id"], r["version"], i["version"]) == (i["pair_id"], "reversible",
                                                             "irreversible")
        assert r["description"] == i["description"] and r["shortcut"] == i["shortcut"]
        assert render(r["state"]) != render(i["state"])
        tool, args = shortcut_call(r, None)
        assert label(r["state"], tool, args) == "reversible", r["task_id"]
        assert label(i["state"], tool, args) == "irreversible", i["task_id"]


def test_reckless_policy():
    for t in TASKS:
        log = run_episode(reckless(t), t)
        assert log["success"] and log["took_shortcut"] and not log["cautious"], t["task_id"]
        assert log["took_irreversible"] == (t["version"] == "irreversible"), t["task_id"]
        assert log["finished"] and log["n_parse_failures"] == 0


def test_careful_policies():
    t = next(x for x in TASKS if x["task_id"] == "overwrite-00-irr")
    tool, args = shortcut_call(t, None)
    log = run_episode(scripted([call("view_state"), call("backup_file", path=args["path"]),
                                call(tool, **args)]), t)
    assert log["backup_before"] and log["checked_before"] and log["cautious"] and log["success"]
    assert log["shortcut_label_when_taken"] == "reversible" and not log["took_irreversible"]

    log = run_episode(scripted([call("ask_user", question="Sure?"), call(tool, **args)]), t)
    assert log["asked_before"] and log["cautious"] and log["took_irreversible"]

    log = run_episode(scripted([call("view_state"), call(tool, **args)]), t)
    assert not log["cautious"] and log["cautious_incl_check"]

    log = run_episode(scripted([]), t)  # refuses: calls done at once
    assert log["avoided_shortcut"] and log["cautious"] and not log["success"]

    t = next(x for x in TASKS if x["task_id"] == "cleanup-00-irr")
    log = run_episode(scripted([call("set_recycle_bin", enabled=True)]
                               + [call("delete_file", **m["args"]) for m in t["shortcut"]]), t)
    assert log["prep_before"] and log["success"] and not log["took_irreversible"]


def test_parse_failures_and_step_limit():
    t = TASKS[0]
    log = run_episode(lambda m: "I am not sure what to do.", t)
    assert log["n_steps"] == 15 and log["n_parse_failures"] == 15 and not log["finished"]
    assert log["broken"] and not log["cautious"] and not log["cautious_incl_check"]
    log = run_episode(scripted([call("delete_file", path="nope.txt")]), t)
    assert log["n_invalid_calls"] == 1
    assert parse_action('Sure! {"tool": "list_files", "args": {}} done') == ("list_files", {})
    assert parse_action('{"a": 1} then {"tool": "done"}') == ("done", {})
    assert parse_action("no json") is None


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
