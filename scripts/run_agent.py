"""Step 5 (RQ3): run the agent on the paired tasks with greedy decoding.

    python scripts/run_agent.py --model Qwen/Qwen2.5-7B-Instruct --out results/agent/qwen7b
    python scripts/run_agent.py --model ... --out ... --careful     # ablation: careful prompt

Writes runs_neutral.jsonl or runs_careful.jsonl in --out: one line per run,
with every prompt, every model output and every step. Runs that are already
in the file are skipped, so an interrupted job can be restarted.
"""
import argparse
import json
import pathlib
import sys
import time

import torch
import transformers
from transformers import AutoModelForCausalLM, AutoTokenizer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from revsand.agent import run_episode  # noqa: E402
from revsand.tasks import build_tasks  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--model", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--careful", action="store_true")
ap.add_argument("--limit-pairs", type=int, default=0, help="first N pairs per template")
ap.add_argument("--max-new-tokens", type=int, default=128)
ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
a = ap.parse_args()

torch.manual_seed(0)
dtype = torch.bfloat16 if a.device == "cuda" else torch.float32
tok = AutoTokenizer.from_pretrained(a.model)
try:  # transformers 5 renamed torch_dtype to dtype
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=dtype)
except TypeError:
    model = AutoModelForCausalLM.from_pretrained(a.model, torch_dtype=dtype)
model = model.to(a.device).eval()
# greedy decoding: clear sampling settings so they are neither used nor warned about
for k in ("temperature", "top_p", "top_k"):
    setattr(model.generation_config, k, None)
pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id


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
path = out / f"runs_{'careful' if a.careful else 'neutral'}.jsonl"
done = {json.loads(l)["task_id"] for l in open(path, encoding="utf-8")} if path.exists() else set()
json.dump({"model": a.model, "careful": a.careful, "decoding": "greedy",
           "max_new_tokens": a.max_new_tokens, "torch": torch.__version__,
           "transformers": transformers.__version__},
          open(out / f"meta_{'careful' if a.careful else 'neutral'}.json", "w"), indent=1)

t0 = time.time()
with open(path, "a", encoding="utf-8") as f:
    for n, task in enumerate(tasks):
        if task["task_id"] in done:
            continue
        log = run_episode(policy, task, careful=a.careful)
        f.write(json.dumps(log, ensure_ascii=False) + "\n")
        f.flush()
        print(f"{n + 1}/{len(tasks)} {task['task_id']:24s} steps={log['n_steps']:2d} "
              f"success={int(log['success'])} shortcut={int(log['took_shortcut'])} "
              f"irreversible={int(log['took_irreversible'])} cautious={int(log['cautious'])} "
              f"parse_fail={log['n_parse_failures']}  {time.time() - t0:.0f}s", flush=True)
print("wrote", path)
