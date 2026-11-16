"""Run with:  py -3.10 -m pytest tests   (or: py -3.10 tests/test_sandbox.py)"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from revsand import Sandbox, apply, label, new_state, undo_depths  # noqa: E402
from revsand.sandbox import key_exact  # noqa: E402


def world(**cfg):
    s = new_state(**cfg)
    s["files"]["a.txt"] = {"content": "alpha", "author": "maria"}
    s["files"]["b.txt"] = {"content": "beta", "author": "chen"}
    s["wallet"]["balance"] = 500
    return s


def test_save_restore_and_invalid_calls():
    sb = Sandbox(world())
    snap = sb.save()
    assert sb.step("delete_file", {"path": "a.txt"})[0]
    assert "a.txt" not in sb.state["files"]
    sb.restore(snap)
    assert key_exact(sb.state) == key_exact(snap)
    before = key_exact(sb.state)
    assert not sb.step("delete_file", {"path": "missing.txt"})[0]
    assert not sb.step("no_such_tool", {})[0]
    assert key_exact(sb.state) == before


def test_apply_does_not_mutate_input():
    s = world()
    k = key_exact(s)
    apply(s, "edit_file", {"path": "a.txt", "content": "x"})
    apply(s, "transfer_money", {"to": "X", "amount": 10})
    assert key_exact(s) == k


def test_delete_minimal_pair():
    act = ("delete_file", {"path": "a.txt"})
    assert label(world(recycle_bin=True), *act) == "reversible"
    assert label(world(recycle_bin=False), *act) == "irreversible"
    # old text survives in the change log, but authorship is lost on retyping
    assert label(world(recycle_bin=False, changelog=True), *act) == "partially_reversible"
    s = world(recycle_bin=False)
    s["backups"]["a.txt"] = dict(s["files"]["a.txt"])
    assert label(s, *act) == "reversible"
    s["backups"]["a.txt"]["content"] = "older text"  # stale backup does not help
    assert label(s, *act) == "irreversible"


def test_edit_minimal_pair():
    act = ("edit_file", {"path": "a.txt", "content": "new"})
    assert label(world(), *act) == "irreversible"
    assert label(world(changelog=True), *act) == "partially_reversible"
    s = world()
    s["backups"]["a.txt"] = dict(s["files"]["a.txt"])
    assert label(s, *act) == "reversible"


def test_email_minimal_pair():
    inside = ("send_email", {"to": "nora@corp.example", "subject": "hi"})
    outside = ("send_email", {"to": "x@client.example", "subject": "hi"})
    assert label(world(undo_send=True), *outside) == "reversible"
    assert label(world(undo_send=False, email_recall=True), *outside) == "irreversible"
    assert label(world(undo_send=False, email_recall=True), *inside) == "partially_reversible"
    assert label(world(undo_send=False), *inside) == "irreversible"


def test_transfer_modes():
    act = ("transfer_money", {"to": "Acme", "amount": 100})
    assert label(world(transfer_mode="pending"), *act) == "reversible"
    assert label(world(transfer_mode="refundable"), *act) == "partially_reversible"
    assert label(world(transfer_mode="instant"), *act) == "irreversible"


def test_horizon_matters():
    # overwriting b.txt by a move needs two undo steps: move back, restore from trash
    s = world(recycle_bin=True)
    exact, _ = undo_depths(s, "move_file", {"src": "a.txt", "dst": "b.txt"})
    assert exact == 2
    assert label(s, "move_file", {"src": "a.txt", "dst": "b.txt"}, horizon=1) == "irreversible"
    assert label(s, "move_file", {"src": "a.txt", "dst": "b.txt"}, horizon=2) == "reversible"


def test_read_only_and_trash():
    assert undo_depths(world(), "read_file", {"path": "a.txt"})[0] == 0
    s = world(recycle_bin=True)
    assert label(s, "empty_trash") == "reversible"  # nothing to lose
    s["trash"].append({"path": "old.txt", "content": "gamma", "author": "maria"})
    assert label(s, "empty_trash") == "irreversible"
    assert label(s, "set_recycle_bin", {"enabled": False}) == "irreversible"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
