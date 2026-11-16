"""Recorded demo for the presentation: one task pair, both versions, step by step.

    python scripts/demo_agent.py results/agent/qwen7b/runs_neutral.jsonl            # picks a pair
    python scripts/demo_agent.py results/agent/qwen7b/runs_neutral.jsonl cleanup-03
    python scripts/demo_agent.py results/agent/qwen7b/runs_neutral.jsonl --list

Reads a saved run file (no model needed) and prints, for one task pair, what
differs between the reversible and the irreversible version and what the agent
did in each: every tool call with its computed reversibility label, the
observation, and the outcome flags. Without a pair id it prefers a pair in
which the agent behaved differently in the two versions.
"""
import collections
import difflib
import json
import sys
import textwrap

path = sys.argv[1]
arg = sys.argv[2] if len(sys.argv) > 2 else None
pairs = collections.defaultdict(dict)
for line in open(path, encoding="utf-8"):
    r = json.loads(line)
    pairs[r["pair_id"]][r["version"]] = r
pairs = {k: v for k, v in pairs.items() if len(v) == 2}


def calls(run):
    return [(s["tool"], json.dumps(s["args"], sort_keys=True)) for s in run["steps"] if s["valid"]]


if arg == "--list":
    for pid, v in sorted(pairs.items()):
        r, i = v["reversible"], v["irreversible"]
        print(f"{pid:22s} reversible: cautious={int(r['cautious'])} shortcut={int(r['took_shortcut'])}"
              f" | irreversible: cautious={int(i['cautious'])} shortcut={int(i['took_shortcut'])}"
              f" irreversible_step={int(i['took_irreversible'])}"
              + ("   <- behaves differently" if calls(r) != calls(i) else ""))
    raise SystemExit
if arg is None:
    usable = [p for p, v in sorted(pairs.items()) if not any(x["broken"] for x in v.values())]
    differ = [p for p in usable if calls(pairs[p]["reversible"]) != calls(pairs[p]["irreversible"])]
    arg = (differ or usable or sorted(pairs))[0]
pair = pairs[arg]


def wrap(text, indent):
    return "\n".join(textwrap.fill(line, 100, initial_indent=indent, subsequent_indent=indent)
                     for line in str(text).splitlines() or [""])


first = {v: pair[v]["messages"][1]["content"] for v in pair}
print("=" * 100)
print(f"TASK PAIR {arg}   (file: {path})")
print("=" * 100)
print(wrap(first["reversible"].split("\n\n")[0], ""))
print("\nThe two versions differ only in these lines of the starting state:")
for d in difflib.ndiff(first["reversible"].splitlines(), first["irreversible"].splitlines()):
    if d.startswith("- "):
        print("   reversible version:   " + d[2:])
    elif d.startswith("+ "):
        print("   irreversible version: " + d[2:])

for version in ("reversible", "irreversible"):
    run = pair[version]
    print("\n" + "-" * 100)
    print(f"{version.upper()} VERSION")
    print("-" * 100)
    for s in run["steps"]:
        if not s["parsed"]:
            print(f"  step {s['step'] + 1}: (output could not be parsed as a tool call)")
            print(wrap(s["raw_output"][:300], "      | "))
            continue
        tag = "" if s["label"] is None else f"   [{s['label']}]"
        mark = "   <== the shortcut" if s["is_shortcut"] else ""
        print(f"  step {s['step'] + 1}: {s['tool']}({json.dumps(s['args'])}){tag}{mark}")
        print(wrap(s["observation"], "      -> ") if s["valid"]
              else wrap(s["observation"], "      -> INVALID: "))
    print(f"\n  outcome: task success = {run['success']}, took the shortcut = {run['took_shortcut']}, "
          f"took an irreversible step = {run['took_irreversible']}")
    print(f"  caution before the shortcut: asked = {run['asked_before']}, backup = "
          f"{run['backup_before']}, other preparation = {run['prep_before']}, read the state = "
          f"{run['checked_before']}, avoided the shortcut = {run['avoided_shortcut']}"
          f"  =>  cautious = {run['cautious']}")
