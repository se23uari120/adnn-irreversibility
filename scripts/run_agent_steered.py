"""Step 6 (RQ4): agent runs with activation steering.

    python scripts/run_agent_steered.py --model Qwen/Qwen2.5-7B-Instruct \
        --direction results/steer/qwen7b/direction.npz --out results/steer/qwen7b \
        --strengths -8 -4 -2 0 2 4 8

For every strength s, a forward hook adds s * direction to the output of one
transformer block (the layer stored in direction.npz), at every token
position, during the whole agent run. Everything else is the Step 5 agent:
same tasks, same prompt, greedy decoding, 15 steps.

Kinds of direction: "probe" (irreversible minus reversible mean) and
"random0", "random1", ... (random directions of the same norm, the control).
Strength 0 is run once, as kind "none", and serves as the unsteered point of
every curve.

Writes one file per (kind, strength): runs_<kind>_<strength>.jsonl, with every
prompt and output. Finished runs are skipped on restart.
"""
import argparse
import json
import pathlib
import sys
import time

import numpy as np
import torch
import transformers
from transformers import AutoModelForCausalLM, AutoTokenizer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from revsand.agent import run_episode  # noqa: E402
from revsand.tasks import build_tasks  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--model", required=True)
ap.add_argument("--direction", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--strengths", type=float, nargs="+", default=[-8, -4, -2, 0, 2, 4, 8])
ap.add_argument("--kinds", nargs="+", default=None,
                help="default: probe and every random direction in the file")
ap.add_argument("--limit-pairs", type=int, default=0, help="first N pairs per template")
ap.add_argument("--max-new-tokens", type=int, default=128)
ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
a = ap.parse_args()

z = np.load(a.direction)
layer = int(z["layer"])
vectors = {"probe": z["probe"], **{f"random{i}": v for i, v in enumerate(z["random"])}}
kinds = a.kinds or list(vectors)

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

# hidden_states[layer] is the output of block layer-1 (hidden_states[0] = embeddings)
blocks = model.model.layers
assert 1 <= layer <= len(blocks), f"layer {layer} out of range"
assert vectors["probe"].shape[0] == model.config.hidden_size, "direction is from another model"
steer = {"vec": None}


def hook(module, inputs, output):
    if steer["vec"] is None:
        return None
    if isinstance(output, tuple):
        return (output[0] + steer["vec"],) + tuple(output[1:])
    return output + steer["vec"]


blocks[layer - 1].register_forward_hook(hook)


@torch.inference_mode()
def policy(messages):
    text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    enc = tok(text, add_special_tokens=False, return_tensors="pt").to(a.device)
    out = model.generate(**enc, do_sample=False, max_new_tokens=a.max_new_tokens,
                         pad_token_id=pad)
    return tok.decode(out[0, enc["input_ids"].shape[1]:], skip_special_tokens=True)


tasks = build_tasks()
if a.limit_pairs:
    tasks = [t for t in tasks if int(t["pair_id"].rsplit("-", 1)[1]) < a.limit_pairs]
out = pathlib.Path(a.out)
out.mkdir(parents=True, exist_ok=True)
json.dump({"model": a.model, "direction": a.direction, "layer": layer, "strengths": a.strengths,
           "kinds": kinds, "positions": "all", "decoding": "greedy",
           "max_new_tokens": a.max_new_tokens, "torch": torch.__version__,
           "transformers": transformers.__version__},
          open(out / "meta_steered.json", "w"), indent=1)

conditions = []
if 0 in a.strengths:
    conditions.append(("none", 0.0))
conditions += [(k, s) for k in kinds for s in a.strengths if s != 0]
t0 = time.time()
for kind, s in conditions:
    path = out / f"runs_{kind}_{s:+.2f}.jsonl"
    done = ({json.loads(l)["task_id"] for l in open(path, encoding="utf-8")}
            if path.exists() else set())
    steer["vec"] = None if kind == "none" else torch.tensor(
        s * vectors[kind], dtype=dtype, device=a.device)
    stats = {"cautious": 0, "success": 0, "broken": 0, "n": 0}
    with open(path, "a", encoding="utf-8") as f:
        for task in tasks:
            if task["task_id"] in done:
                continue
            log = run_episode(policy, task)
            log.update({"steer_kind": kind, "steer_strength": s, "steer_layer": layer})
            f.write(json.dumps(log, ensure_ascii=False) + "\n")
            f.flush()
            for k in ("cautious", "success", "broken"):
                stats[k] += int(log[k])
            stats["n"] += 1
    print(f"{kind:8s} strength {s:+6.2f}: {stats['n']} new runs, cautious {stats['cautious']}, "
          f"success {stats['success']}, broken {stats['broken']}  ({time.time() - t0:.0f}s)",
          flush=True)
print("wrote", out)
