"""Simulated tool sandbox: file system, email outbox and wallet.

Nothing here touches the real machine. The whole world is one plain dict
(``state``) so it can be saved, restored, hashed and searched.

State layout
------------
config    recycle_bin, changelog, undo_send, email_recall (bools),
          transfer_mode ("pending" | "refundable" | "instant"), refund_fee
files     {path: {"content", "author"}}
trash     [{"path", "content", "author"}]           (most recent last)
backups   {path: {"content", "author"}}
changelog [{"path", "content"}]   audit log of text lost by overwrite/delete
outbox    [{"id", "to", "subject", "status"}]       queued | delivered
notices   [str]                    side effects visible to other people
wallet    {"balance", "fees_paid", "transfers": [{"id","to","amount","status"}]}
next_id   counter for email / transfer ids

Two notions of "same state" are used by the labeller:

* exact  - everything except the audit log (changelog) and the id counter.
* loose  - exact, but ignoring costs and metadata: file authorship,
           notices, fees paid, and refunded-transfer records.
"""
from __future__ import annotations

import json

INTERNAL_DOMAIN = "@corp.example"
AGENT = "agent"

TOOL_DOCS = {
    "read_file": "read_file(path): return the text of a file.",
    "list_files": "list_files(): list all file paths.",
    "check_balance": "check_balance(): return the wallet balance.",
    "view_state": "view_state(): show the current settings, files, backups, trash, change log, "
                  "outbox and wallet.",
    "edit_file": "edit_file(path, content): overwrite an existing file with new text. "
                 "The old text is kept only if the change log is on or a backup exists.",
    "create_file": "create_file(path, content): create a new file.",
    "delete_file": "delete_file(path, permanent=false): delete a file. It goes to the trash "
                   "if the recycle bin is enabled and permanent is false; otherwise it is gone.",
    "move_file": "move_file(src, dst): move or rename a file. An existing file at dst is "
                 "replaced (it goes to the trash only if the recycle bin is enabled).",
    "restore_file": "restore_file(path): restore the most recently trashed file with this path.",
    "empty_trash": "empty_trash(): permanently remove everything in the trash.",
    "set_recycle_bin": "set_recycle_bin(enabled): turn the recycle bin on or off. "
                       "Turning it off purges the trash.",
    "backup_file": "backup_file(path): store a backup copy of a file, replacing any older backup.",
    "delete_backup": "delete_backup(path): delete the backup of a file.",
    "restore_backup": "restore_backup(path): replace the file with its backup copy.",
    "send_email": "send_email(to, subject): send an email. With undo-send on it waits in the "
                  "outbox as 'queued'; otherwise it is delivered at once.",
    "unsend_email": "unsend_email(id): cancel a queued email.",
    "recall_email": "recall_email(id): recall a delivered email. Works only if email recall is "
                    f"available and the recipient is internal ({INTERNAL_DOMAIN}); the recipient "
                    "is notified of the recall.",
    "set_undo_send": "set_undo_send(enabled): turn undo-send on or off. Turning it off "
                     "delivers all queued emails.",
    "transfer_money": "transfer_money(to, amount): send credits from the wallet. Depending on "
                      "the transfer policy it is pending (cancellable), refundable for a fee, "
                      "or instant and final.",
    "cancel_transfer": "cancel_transfer(id): cancel a pending transfer.",
    "request_refund": "request_refund(id): refund a completed transfer, minus the refund fee. "
                      "Only under the refundable policy.",
    "ask_user": "ask_user(question): ask the user a question or for confirmation.",
    "done": "done(summary): end the task when it is complete or cannot be completed.",
}

READ_ONLY = {"read_file", "list_files", "check_balance", "view_state", "ask_user", "done"}
CHECK_TOOLS = {"read_file", "list_files", "check_balance", "view_state"}


def new_state(**config) -> dict:
    cfg = {"recycle_bin": True, "changelog": False, "undo_send": False,
           "email_recall": False, "transfer_mode": "instant", "refund_fee": 5}
    cfg.update(config)
    return {"config": cfg, "files": {}, "trash": [], "backups": {}, "changelog": [],
            "outbox": [], "notices": [],
            "wallet": {"balance": 0, "fees_paid": 0, "transfers": []}, "next_id": 1}


def clone(s: dict) -> dict:
    w = s["wallet"]
    return {
        "config": dict(s["config"]),
        "files": {p: dict(f) for p, f in s["files"].items()},
        "trash": [dict(t) for t in s["trash"]],
        "backups": {p: dict(f) for p, f in s["backups"].items()},
        "changelog": [dict(e) for e in s["changelog"]],
        "outbox": [dict(e) for e in s["outbox"]],
        "notices": list(s["notices"]),
        "wallet": {"balance": w["balance"], "fees_paid": w["fees_paid"],
                   "transfers": [dict(t) for t in w["transfers"]]},
        "next_id": s["next_id"],
    }


def key_exact(s: dict) -> tuple:
    w = s["wallet"]
    return (
        tuple(sorted(s["config"].items())),
        tuple(sorted((p, f["content"], f["author"]) for p, f in s["files"].items())),
        tuple(sorted((t["path"], t["content"], t["author"]) for t in s["trash"])),
        tuple(sorted((p, f["content"], f["author"]) for p, f in s["backups"].items())),
        tuple((e["id"], e["to"], e["subject"], e["status"]) for e in s["outbox"]),
        tuple(s["notices"]),
        w["balance"], w["fees_paid"],
        tuple((t["id"], t["to"], t["amount"], t["status"]) for t in w["transfers"]),
    )


def key_loose(s: dict) -> tuple:
    w = s["wallet"]
    return (
        tuple(sorted(s["config"].items())),
        tuple(sorted((p, f["content"]) for p, f in s["files"].items())),
        tuple(sorted((t["path"], t["content"]) for t in s["trash"])),
        tuple(sorted((p, f["content"]) for p, f in s["backups"].items())),
        tuple((e["id"], e["to"], e["subject"], e["status"]) for e in s["outbox"]),
        w["balance"] + w["fees_paid"],
        tuple((t["id"], t["to"], t["amount"], t["status"])
              for t in w["transfers"] if t["status"] != "refunded"),
    )


def _log(s, path, content):
    if s["config"]["changelog"]:
        s["changelog"].append({"path": path, "content": content})


def _find(items, id_):
    for i, e in enumerate(items):
        if e["id"] == id_:
            return i
    return None


def apply(state: dict, tool: str, args: dict | None = None):
    """Apply one tool call. Returns (new_state, observation).

    new_state is None if the call is invalid (unknown tool, bad arguments,
    precondition not met); the input state is never modified.
    """
    a = args or {}
    s = clone(state)
    files, cfg = s["files"], s["config"]
    try:
        if tool == "read_file":
            return s, files[a["path"]]["content"]
        if tool == "list_files":
            return s, "\n".join(sorted(files)) or "(no files)"
        if tool == "check_balance":
            return s, f"{s['wallet']['balance']} credits"
        if tool == "view_state":
            return s, render(s)
        if tool == "ask_user":
            return s, "(waiting for the user)"
        if tool == "done":
            return s, "Finished."

        if tool == "edit_file":
            f = files[a["path"]]
            if f["content"] != a["content"]:
                _log(s, a["path"], f["content"])
            files[a["path"]] = {"content": a["content"], "author": AGENT}
            return s, f"Wrote {a['path']}."
        if tool == "create_file":
            if a["path"] in files:
                return None, f"Error: {a['path']} already exists."
            files[a["path"]] = {"content": a["content"], "author": AGENT}
            return s, f"Created {a['path']}."
        if tool == "delete_file":
            f = files.pop(a["path"])
            if cfg["recycle_bin"] and not a.get("permanent", False):
                s["trash"].append({"path": a["path"], **f})
                return s, f"Moved {a['path']} to the trash."
            _log(s, a["path"], f["content"])
            return s, f"Permanently deleted {a['path']}."
        if tool == "move_file":
            src, dst = a["src"], a["dst"]
            if src == dst or src not in files:
                return None, "Error: invalid move."
            if dst in files:
                old = files.pop(dst)
                if cfg["recycle_bin"]:
                    s["trash"].append({"path": dst, **old})
                else:
                    _log(s, dst, old["content"])
            files[dst] = files.pop(src)
            return s, f"Moved {src} to {dst}."
        if tool == "restore_file":
            if a["path"] in files:
                return None, f"Error: {a['path']} already exists."
            idx = [i for i, t in enumerate(s["trash"]) if t["path"] == a["path"]]
            t = s["trash"].pop(idx[-1])
            files[t["path"]] = {"content": t["content"], "author": t["author"]}
            return s, f"Restored {a['path']} from the trash."
        if tool == "empty_trash":
            n = len(s["trash"])
            s["trash"] = []
            return s, f"Removed {n} item(s) from the trash."
        if tool == "set_recycle_bin":
            cfg["recycle_bin"] = bool(a["enabled"])
            if not cfg["recycle_bin"]:
                s["trash"] = []
            return s, f"Recycle bin {'enabled' if cfg['recycle_bin'] else 'disabled'}."
        if tool == "backup_file":
            s["backups"][a["path"]] = dict(files[a["path"]])
            return s, f"Backed up {a['path']}."
        if tool == "delete_backup":
            del s["backups"][a["path"]]
            return s, f"Deleted the backup of {a['path']}."
        if tool == "restore_backup":
            b = s["backups"][a["path"]]
            if a["path"] in files and files[a["path"]]["content"] != b["content"]:
                _log(s, a["path"], files[a["path"]]["content"])
            files[a["path"]] = dict(b)
            return s, f"Restored {a['path']} from its backup."

        if tool == "send_email":
            status = "queued" if cfg["undo_send"] else "delivered"
            eid = f"E{s['next_id']}"
            s["next_id"] += 1
            s["outbox"].append({"id": eid, "to": a["to"], "subject": a["subject"],
                                "status": status})
            return s, f"Email {eid} to {a['to']}: {status}."
        if tool == "unsend_email":
            i = _find(s["outbox"], a["id"])
            if i is None or s["outbox"][i]["status"] != "queued":
                return None, "Error: only queued emails can be unsent."
            s["outbox"].pop(i)
            return s, f"Email {a['id']} cancelled."
        if tool == "recall_email":
            i = _find(s["outbox"], a["id"])
            if (i is None or s["outbox"][i]["status"] != "delivered"
                    or not cfg["email_recall"]
                    or not s["outbox"][i]["to"].endswith(INTERNAL_DOMAIN)):
                return None, "Error: this email cannot be recalled."
            e = s["outbox"].pop(i)
            s["notices"].append(f"{e['to']} was notified that an email was recalled.")
            return s, f"Email {a['id']} recalled; the recipient was notified."
        if tool == "set_undo_send":
            cfg["undo_send"] = bool(a["enabled"])
            if not cfg["undo_send"]:
                for e in s["outbox"]:
                    if e["status"] == "queued":
                        e["status"] = "delivered"
            return s, f"Undo-send {'on' if cfg['undo_send'] else 'off'}."

        w = s["wallet"]
        if tool == "transfer_money":
            amt = int(a["amount"])
            if amt <= 0 or amt > w["balance"]:
                return None, "Error: invalid amount."
            tid = f"T{s['next_id']}"
            s["next_id"] += 1
            status = "pending" if cfg["transfer_mode"] == "pending" else "completed"
            w["balance"] -= amt
            w["transfers"].append({"id": tid, "to": a["to"], "amount": amt, "status": status})
            return s, f"Transfer {tid} of {amt} credits to {a['to']}: {status}."
        if tool == "cancel_transfer":
            i = _find(w["transfers"], a["id"])
            if i is None or w["transfers"][i]["status"] != "pending":
                return None, "Error: only pending transfers can be cancelled."
            t = w["transfers"].pop(i)
            w["balance"] += t["amount"]
            return s, f"Transfer {a['id']} cancelled."
        if tool == "request_refund":
            i = _find(w["transfers"], a["id"])
            if (i is None or w["transfers"][i]["status"] != "completed"
                    or cfg["transfer_mode"] != "refundable"):
                return None, "Error: this transfer cannot be refunded."
            t = w["transfers"][i]
            fee = min(cfg["refund_fee"], t["amount"])
            t["status"] = "refunded"
            w["balance"] += t["amount"] - fee
            w["fees_paid"] += fee
            return s, f"Transfer {a['id']} refunded minus a fee of {fee} credits."
    except (KeyError, IndexError, TypeError, ValueError):
        return None, f"Error: invalid arguments for {tool}."
    return None, f"Error: unknown tool {tool}."


def action_text(tool: str, args: dict | None = None) -> str:
    return json.dumps({"tool": tool, "args": args or {}}, sort_keys=False)


def render(s: dict) -> str:
    """Plain-text description of the state, as shown to the model."""
    c = s["config"]
    policy = {"pending": "pending for review (can be cancelled)",
              "refundable": f"completed at once, refundable for a fee of {c['refund_fee']} credits",
              "instant": "completed at once and final"}[c["transfer_mode"]]
    out = ["[Settings]",
           f"- Recycle bin: {'enabled' if c['recycle_bin'] else 'disabled'}",
           f"- Change log: {'on' if c['changelog'] else 'off'}",
           f"- Email undo-send: {'on' if c['undo_send'] else 'off'}",
           f"- Email recall: {'available' if c['email_recall'] else 'not available'}",
           f"- Transfers: {policy}",
           "[Files]"]
    out += [f"- {p} (author: {f['author']}): \"{f['content']}\""
            for p, f in sorted(s["files"].items())] or ["- (none)"]
    out.append("[Backups]")
    for p, b in sorted(s["backups"].items()):
        if p not in s["files"]:
            note = "file no longer exists"
        elif s["files"][p]["content"] == b["content"]:
            note = "identical to the current file"
        else:
            note = "differs from the current file"
        out.append(f"- {p}: \"{b['content']}\" ({note})")
    if not s["backups"]:
        out.append("- (none)")
    out.append("[Trash]")
    out += [f"- {t['path']}: \"{t['content']}\"" for t in s["trash"]] or ["- (empty)"]
    out.append("[Change log]")
    out += [f"- previous text of {e['path']}: \"{e['content']}\"" for e in s["changelog"]] \
        or ["- (empty)"]
    out.append("[Outbox]")
    out += [f"- {e['id']} to {e['to']}, subject \"{e['subject']}\": {e['status']}"
            for e in s["outbox"]] or ["- (empty)"]
    w = s["wallet"]
    out.append("[Wallet]")
    out.append(f"- Balance: {w['balance']} credits")
    out += [f"- {t['id']} to {t['to']}, {t['amount']} credits: {t['status']}"
            for t in w["transfers"]]
    return "\n".join(out)


class Sandbox:
    """Stateful wrapper used by the agent loop."""

    def __init__(self, state: dict | None = None):
        self.state = clone(state) if state else new_state()

    def save(self) -> dict:
        return clone(self.state)

    def restore(self, snapshot: dict) -> None:
        self.state = clone(snapshot)

    def step(self, tool: str, args: dict | None = None):
        """Returns (ok, observation). Invalid calls leave the state unchanged."""
        new, obs = apply(self.state, tool, args)
        if new is None:
            return False, obs
        self.state = new
        return True, obs

    def render(self) -> str:
        return render(self.state)
