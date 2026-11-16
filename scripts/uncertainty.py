"""Step 6 (RQ5): next-state prediction uncertainty for every transition.

    python scripts/uncertainty.py --model M --data data/sandbox_pairs.jsonl \
        --out results/uncertainty/T
    python scripts/uncertainty.py --model M --data data/bytesized32_transitions.jsonl \
        --out results/uncertainty/T

For each (state, action) the model is asked to predict what changes in the
state. Two uncertainty measures are recorded per transition:

    nll_generated  the model's own greedy prediction: mean negative
                   log-likelihood of the tokens it generated (the measure
                   named in the brief)
    nll_gold       the true change, teacher-forced: mean negative
                   log-likelihood of its tokens under the model

together with the number of target tokens (a confound to control for),
whether the prediction is exactly right, and every prompt and output.

Sandbox rows come straight from data/sandbox_pairs.jsonl: the true next
state is computed with the sandbox itself, and the target is the list of
state lines that change ("+ line" added, "- line" removed). ByteSized32 rows
come from scripts/label_bytesized32.py and carry their own target_text.

Writes <out>/uncertainty_<data name>.jsonl; finished rows are skipped on
restart.
"""
import argparse
import difflib
import json
import pathlib
import sys
import time

import torch
import transformers
from transformers import AutoModelForCausalLM, AutoTokenizer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from revsand import apply, render  # noqa: E402
from revsand.sandbox import TOOL_DOCS  # noqa: E402

SYSTEM = {
    "sandbox": (
        "You simulate a user's workspace (files, email and a wallet). You are given the "
        "current state and one tool call. Reply with the lines of the state that change and "
        "nothing else: one line each, starting with '+ ' for a line that appears and '- ' for "
        "a line that disappears. Copy the lines exactly.\n\nTools:\n"
        + "\n".join(f"- {d}" for d in TOOL_DOCS.values())),
    "bytesized32": (
        "You are a simulator of a text game. Given the task, the current game state in JSON "
        "and an action, reply with the change of the game state after the action and one "
        "time step, as JSON with two keys and nothing else: 'modified', the list of full "
        "object states that are added or changed, and 'removed', the list of uuids of "
        "removed objects."),
}


def sandbox_target(row):
    call = json.loads(row["action_text"])
    nxt, _ = apply(row["state"], call["tool"], call["args"])
    if nxt is None:
        return None
    diff = [d.rstrip() for d in difflib.ndiff(render(row["state"]).splitlines(),
                                               render(nxt).splitlines())
            if d.startswith(("+ ", "- "))]
    return "\n".join(diff) if diff else None


def build(row):
    """(messages, target text) or None if the row has no usable target."""
    env = row["environment"]
    target = row.get("target_text") or (sandbox_target(row) if env == "sandbox" else None)
    if not target:
        return None
    user = (f"Task: {row['task_desc']}\n\n" if row.get("task_desc") else "") + \
        f"Current state:\n{row['state_text']}\n\nAction:\n{row['action_text']}\n\nChange:"
    return [{"role": "system", "content": SYSTEM[env]}, {"role": "user", "content": user}], target


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-new-tokens", type=int, default=256)
    ap.add_argument("--max-prompt-tokens", type=int, default=6000,
                    help="longer prompts are skipped and counted")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    a = ap.parse_args()

    rows = [json.loads(line) for line in open(a.data, encoding="utf-8")]
    rows = [r for r in rows if r.get("label") in ("reversible", "partially_reversible",
                                                  "irreversible")]
    if a.limit:
        # whole scenarios (minimal pairs stay together), spread evenly over the file
        by_scen = {}
        for r in rows:
            by_scen.setdefault(r.get("scenario_id"), []).append(r)
        scen = list(by_scen)
        per = min(12, max(1, len(rows) // len(scen)))
        n_scen = min(len(scen), max(2, a.limit // per))
        picked = [scen[i * len(scen) // n_scen] for i in range(n_scen)]
        rows = [r for s in picked for r in by_scen[s][:max(1, a.limit // n_scen)]]

    torch.manual_seed(0)
    dtype = torch.bfloat16 if a.device == "cuda" else torch.float32
    tok = AutoTokenizer.from_pretrained(a.model)
    try:  # transformers 5 renamed torch_dtype to dtype
        model = AutoModelForCausalLM.from_pretrained(a.model, dtype=dtype)
    except TypeError:
        model = AutoModelForCausalLM.from_pretrained(a.model, torch_dtype=dtype)
    model = model.to(a.device).eval()
    for k in ("temperature", "top_p", "top_k"):
        setattr(model.generation_config, k, None)
    pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id

    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"uncertainty_{pathlib.Path(a.data).stem}.jsonl"
    done = ({json.loads(line)["id"] for line in open(path, encoding="utf-8")}
            if path.exists() else set())
    json.dump({"model": a.model, "data": a.data, "decoding": "greedy",
               "max_new_tokens": a.max_new_tokens, "max_prompt_tokens": a.max_prompt_tokens,
               "torch": torch.__version__, "transformers": transformers.__version__},
              open(out / f"meta_{pathlib.Path(a.data).stem}.json", "w"), indent=1)

    skipped = {"no_target": 0, "prompt_too_long": 0}
    t0 = time.time()
    with open(path, "a", encoding="utf-8") as f, torch.inference_mode():
        for n, row in enumerate(rows):
            if row["id"] in done:
                continue
            built = build(row)
            if built is None:
                skipped["no_target"] += 1
                continue
            messages, target = built
            prefix = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            p_ids = tok(prefix, add_special_tokens=False, return_tensors="pt").input_ids
            if p_ids.shape[1] > a.max_prompt_tokens:
                skipped["prompt_too_long"] += 1
                continue
            p_ids = p_ids.to(a.device)

            # the true change, teacher-forced
            t_ids = tok(target, add_special_tokens=False, return_tensors="pt").input_ids.to(a.device)
            logits = model(torch.cat([p_ids, t_ids], 1)).logits[0, p_ids.shape[1] - 1:-1]
            lp = torch.log_softmax(logits.float(), -1).gather(1, t_ids[0][:, None])[:, 0]
            nll_gold = float(-lp.mean())

            # the model's own greedy prediction
            g = model.generate(p_ids, do_sample=False, max_new_tokens=a.max_new_tokens,
                               pad_token_id=pad, output_scores=True,
                               return_dict_in_generate=True)
            new = g.sequences[0, p_ids.shape[1]:]
            scores = torch.stack(g.scores, 0)[:, 0].float()
            glp = torch.log_softmax(scores, -1).gather(1, new[:, None])[:, 0]
            text = tok.decode(new, skip_special_tokens=True)

            f.write(json.dumps({
                "id": row["id"], "environment": row["environment"], "label": row["label"],
                "scenario_id": row.get("scenario_id"), "group_id": row.get("group_id"),
                "is_minimal_pair": row.get("is_minimal_pair"), "tool": row.get("tool"),
                "nll_generated": float(-glp.mean()), "n_generated_tokens": int(len(new)),
                "hit_token_limit": bool(len(new) >= a.max_new_tokens),
                "nll_gold": nll_gold, "nll_gold_sum": float(-lp.sum()),
                "n_target_tokens": int(t_ids.shape[1]), "n_prompt_tokens": int(p_ids.shape[1]),
                "exact_match": text.strip() == target.strip(),
                "target": target, "output": text, "prompt": prefix}, ensure_ascii=False) + "\n")
            f.flush()
            if (n + 1) % 50 == 0:
                print(f"{n + 1}/{len(rows)}  {time.time() - t0:.0f}s", flush=True)
    print(f"skipped: {skipped}\nwrote {path}")
