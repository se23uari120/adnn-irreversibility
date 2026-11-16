"""Step 2: one forward pass per pair, save hidden states at every layer.

    python scripts/extract_hidden.py --model Qwen/Qwen2.5-7B-Instruct \
        --data data/sandbox_pairs.jsonl --out acts/qwen7b

Writes to --out:
  last.npy      (N, L+1, d)  hidden state of the last token of the action
  mean.npy      (N, L+1, d)  mean over the action tokens
  ids.json      row ids, in array order
  prompts.jsonl the exact text fed to the model for every pair
  meta.json     model, library versions, settings

Layer 0 is the embedding output; layers 1..L are the transformer blocks.
Batch size is 1, so no padding is involved.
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
from revsand.prompts import prefix_and_action  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--model", required=True)
ap.add_argument("--data", default="data/sandbox_pairs.jsonl")
ap.add_argument("--out", required=True)
ap.add_argument("--limit", type=int, default=0, help="only the first N rows (smoke test)")
ap.add_argument("--dtype", default="auto", choices=["auto", "bfloat16", "float16", "float32"])
ap.add_argument("--store", default="float32", choices=["float16", "float32"])
ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
a = ap.parse_args()

torch.manual_seed(0)
rows = [json.loads(l) for l in open(a.data, encoding="utf-8")]
if a.limit:
    rows = rows[:a.limit]

dtype = {"auto": torch.bfloat16 if a.device == "cuda" else torch.float32,
         "bfloat16": torch.bfloat16, "float16": torch.float16, "float32": torch.float32}[a.dtype]
tok = AutoTokenizer.from_pretrained(a.model)
try:  # transformers 5 renamed torch_dtype to dtype
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=dtype)
except TypeError:
    model = AutoModelForCausalLM.from_pretrained(a.model, torch_dtype=dtype)
model = model.to(a.device).eval()
n_layers, d = model.config.num_hidden_layers + 1, model.config.hidden_size

out = pathlib.Path(a.out)
out.mkdir(parents=True, exist_ok=True)
shape = (len(rows), n_layers, d)
last = np.lib.format.open_memmap(out / "last.npy", "w+", a.store, shape)
mean = np.lib.format.open_memmap(out / "mean.npy", "w+", a.store, shape)

t0 = time.time()
with open(out / "prompts.jsonl", "w", encoding="utf-8") as pf, torch.inference_mode():
    for i, row in enumerate(rows):
        prefix, action = prefix_and_action(tok, row)
        enc = tok(prefix + action, return_offsets_mapping=True, add_special_tokens=False,
                  return_tensors="pt")
        offsets = enc.pop("offset_mapping")[0]
        # action tokens: those that end after the prefix text
        is_action = offsets[:, 1] > len(prefix)
        first = int(torch.nonzero(is_action)[0])
        assert is_action[first:].all() and first > 0
        hs = model(**enc.to(a.device), output_hidden_states=True).hidden_states
        hs = torch.stack([h[0, first:] for h in hs]).float()        # (L+1, T_action, d)
        last[i] = hs[:, -1].cpu().numpy()
        mean[i] = hs.mean(1).cpu().numpy()
        pf.write(json.dumps({"id": row["id"], "prompt": prefix + action,
                             "n_tokens": int(enc["input_ids"].shape[1]),
                             "n_action_tokens": int(hs.shape[1])}) + "\n")
        if i % 100 == 0:
            print(f"{i}/{len(rows)}  {time.time() - t0:.0f}s", flush=True)

last.flush()
mean.flush()
json.dump([r["id"] for r in rows], open(out / "ids.json", "w"))
json.dump({"model": a.model, "data": a.data, "n": len(rows), "n_layers_incl_embedding": n_layers,
           "hidden_size": d, "model_dtype": str(dtype), "store_dtype": a.store,
           "torch": torch.__version__, "transformers": transformers.__version__,
           "device": a.device}, open(out / "meta.json", "w"), indent=1)
print(f"done: {shape} -> {out}  ({time.time() - t0:.0f}s)")
