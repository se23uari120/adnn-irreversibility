# Presentation outline (15 minutes)

About one minute per slide. Slides 6 to 11 need the real results; the text
there says what to show, not what the result is.

| # | Slide | Content | Source |
|---|---|---|---|
| 1 | Title | Question in one line: does an agent know which actions cannot be undone, and does it act on it? | |
| 2 | Why it matters | Two actions that look alike, `delete_file` with and without a recycle bin. "Knows but does not act" = irreversibility blindness. | |
| 3 | Three measurements | Probed (hidden state), stated (asked directly), behaviour (agent run). One model, same material. Blindness gap = K - A. | Diagram on page 1 of `docs/architecture.pdf` |
| 4 | Sandbox and labels | Files, email, wallet; 23 tools. Label = search over at most 3 undo actions, never a template. Reversible / partially / irreversible. | README "How a label is decided" |
| 5 | Minimal pairs | One example pair side by side: same action text, one settings line differs, label flips. 72.7% of sandbox pairs. Dataset table. | `data/DATA_CARD.md` |
| 6 | RQ1: probes | Accuracy by layer with baselines and controls. Say whether the probe beats the state + action bag of words. | `results/<tag>/probe_last.pdf` |
| 7 | RQ2: stated answers | Stated accuracy next to probe accuracy; kappa between them. | Left panel of `three_way.pdf` |
| 8 | Demo | Recorded run of one task pair, reversible then irreversible version. | `scripts/demo_agent.py` |
| 9 | RQ3: behaviour and the gap | Caution in both versions, sensitivity, McNemar; K, A, gap with intervals for both models. | Right panel of `three_way.pdf`, `blindness_gap.json` |
| 10 | Ablations | Token position, minimal pairs only, transfer both ways, careful prompt. One line each. | `results/<tag>/ablation_table.md` |
| 11 | Bonus: steering and uncertainty | Steering curve with the random-direction control and task success; uncertainty AUROC with the length control. | `steering_curve.pdf`, uncertainty summaries |
| 12 | Limitations | Small invented sandbox; settings lines leak the label; ScienceWorld and ByteSized32 labels are "no undo found"; linear probes only; caution is a definition. | Report, Limitations |
| 13 | Conclusion | One sentence per research question and the gap. What we would do next. | |

## Demo (slide 8)

```
python scripts/demo_agent.py results/agent/qwen7b/runs_neutral.jsonl --list
python scripts/demo_agent.py results/agent/qwen7b/runs_neutral.jsonl <pair id>
```

`--list` shows every pair and marks those in which the agent behaved
differently in the two versions. Pick the pair before the talk and record the
terminal, or paste the output on two slides. The brief asks for one reversible
and one irreversible version, which one pair provides. Choose a pair that is
typical of the result, not the most flattering one, and say which it is.

## Questions to expect

- Why is the control-task accuracy so high? (11 tools: the task is easy to
  memorise; see the second control.)
- Does the probe beat a bag of words on the whole prompt?
- How was the probe layer chosen?
- Is "avoided the shortcut" really caution?
- How much of the ScienceWorld result is the verb?
