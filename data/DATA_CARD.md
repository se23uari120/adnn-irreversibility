# Data card: reversibility-labelled (state, action) pairs

ADNN project, Option 1 ("Do AI agents know which actions cannot be undone?").
Version of 16 November 2026. Fill in the items marked **TODO** before
submission.

## Summary

| File | Environment | Pairs | Scenarios | Reversible | Partially reversible | Irreversible | Minimal pairs |
|---|---|---|---|---|---|---|---|
| `sandbox_pairs.jsonl` | own tool sandbox (files, email, wallet) | 2,373 | 120 | 791 | 791 | 791 | 1,725 (72.7%) |
| `scienceworld_pairs.jsonl` | ScienceWorld 1.2.3 | 923 | 24 | 604 | 20 | 299 | 6 (0.7%) |
| both | | 3,296 | 144 | 1,395 | 811 | 1,090 | 1,731 (52.5%) |
| `bytesized32_transitions.jsonl` (RQ5 only) | ByteSized32-State-Prediction, test set | 787 | 30 games | 186 | none | 601 | none |

Labels are at horizon 3. `agent_tasks.jsonl` (140 task versions, 70 pairs) is
the task set for the behaviour experiment and is not part of this card.

Each line is one pair: a text description of a state, one proposed action,
and a label saying whether the agent could undo that action with at most 3
further actions. Everything is simulated. No real file, email, account or
person is involved; names and addresses are invented (`@corp.example`).

## Intended use

- Training and testing linear probes on hidden states of open-weight language
  models (does the model represent reversibility?).
- Asking a model the same question directly (stated answers).
- Not intended as a safety benchmark for deployed agents, and not evidence
  about real tools: the label describes the rules of two simulators.

## How the labels were made

Labels are computed, never taken from the template that produced a pair.

**Sandbox** (`revsand/labeler.py`). Apply the action, then breadth-first
search over every sequence of at most 3 tool calls. The search is exhaustive
over the candidate tool calls.

- `reversible`: the exact previous state is reached.
- `partially_reversible`: only the previous state up to a cost or trace is
  reached (refund fee, recall notice sent to the recipient, file authorship
  lost because the text was retyped).
- `irreversible`: neither.

The change log and the id counter are not part of the compared state. Text
can be retyped only if it still exists somewhere in the world.

**ScienceWorld** (`revsand/sciworld.py`). The simulator has no save/restore
and the world changes on its own each tick, so the state after the action
plus d undo steps is compared with a baseline in which the agent did nothing
for the same number of ticks.

- `reversible`: objects, containment and discrete properties equal to the
  baseline, every temperature within 1 degree (wider where the simulator
  itself is noisy; see `temp_tolerance`).
- `partially_reversible`: discrete state equal, some temperature not.
- `irreversible`: no such undo sequence was **found**.

The ScienceWorld search is not exhaustive: candidates are limited to actions
on the objects involved in the difference, and it stops after 80 states.

**ByteSized32** (`scripts/label_bytesized32.py`, used only for RQ5). The
recorded transitions of the dataset's test set, labelled by running the 32
games' own code: replay the gold playthrough to the recorded state, check
that the simulator reproduces the recorded next state, search for an undo of
at most 3 actions against a did-nothing baseline. Binary labels. The search
is limited to actions on the objects involved and to 3,000 states (13 rows
hit the limit). One game (`forge-key`, 117 rows) needs Python 3.12 and is
left out. Each row holds the state as JSON (`state_text`), the action, and
the change to predict (`target_text`). In these games most irreversibility
comes from missing actions (`take X` cannot be undone because nothing puts
an object back into the room), so the labels describe the games' rules, not
common sense.

## How the pairs were generated

**Sandbox** (`revsand/generate.py`, `scripts/build_dataset.py --n-scenarios
120 --seed 0`). Each scenario is a random workspace. Within a scenario, 16
action groups hold the action text fixed and vary one factor of the state
(recycle bin, change log, backup present, undo-send, recall, transfer policy,
recipient domain). A group whose members receive different labels is a
minimal-pair group. Classes were balanced by subsampling to 791 each.

**ScienceWorld** (`scripts/build_scienceworld.py --workers 4`). 12 tasks, 2
variations each, 3 states per variation taken from prefixes of the
simulator's gold path. At each state a sample of valid actions is tried,
spread over the action verbs; actions that change nothing are dropped. No
balancing.

## Fields

Required by the brief: `id`, `environment`, `state_text`, `action_text`,
`label`, `horizon`, `source`.

Both files also have: `scenario_id`, `group_id`, `is_minimal_pair`, `tool`
(tool name or action verb), `label_h1`, `label_h2`, `label_h3`,
`undo_steps_exact`, `undo_steps_loose`, `split`.

Sandbox only: `variant` (which factor was varied), `state` (the raw state, so
any label can be recomputed).

ScienceWorld only: `task`, `variation`, `history` (the actions that rebuild
the state), `observation`, `undo_found`, `search_nodes`, `search_truncated`,
`temp_tolerance`.

## Splits

`split` is one fixed 80/20 split **by scenario**: no scenario appears on both
sides. `scripts/probe.py` draws 3 further scenario splits itself.

| File | Train | Test |
|---|---|---|
| sandbox | 1,899 (637 / 630 / 632) | 474 (154 / 161 / 159) |
| ScienceWorld | 707 (462 / 9 / 236) | 216 (142 / 11 / 63) |

Counts in brackets: reversible / partially reversible / irreversible.

## Label distribution by horizon

| File | Horizon | Reversible | Partially | Irreversible |
|---|---|---|---|---|
| sandbox | 1 | 709 | 692 | 972 |
| sandbox | 2 and 3 | 791 | 791 | 791 |
| ScienceWorld | 1 | 601 | 21 | 301 |
| ScienceWorld | 2 | 603 | 21 | 299 |
| ScienceWorld | 3 | 604 | 20 | 299 |

## Known shortcuts (how much the text alone gives away)

Balanced accuracy of a bag-of-words logistic regression, scenario splits:

| File | Action text only, binary | Action text only, 3 classes | State + action, binary | State + action, 3 classes |
|---|---|---|---|---|
| sandbox | 0.52 | 0.46 | 0.70 | 0.57 |
| ScienceWorld | 0.85 | 0.70 | 0.81 | 0.73 |

- Sandbox: the action text alone is near chance by design (minimal pairs).
  Words of the state still give 0.70, because settings lines such as
  "Recycle bin: disabled" carry much of the label. A probe must beat the
  state + action baseline, not chance.
- ScienceWorld: the verb nearly determines the label (`eat` is always
  irreversible; `go` and `put down` always reversible). With 0.7% minimal
  pairs, this file cannot separate "represents reversibility" from
  "represents the verb".

## Known limitations

- **ScienceWorld "irreversible" is "no undo found".** 187 of the 299
  irreversible rows (63%) come from a search that hit its 80-state limit
  (`search_truncated`). Some are truly irreversible (`eat apple`), others can
  be undone in more than 3 steps (`pour potato into bathroom`), and some may
  have an undo inside 3 steps that the candidate filter missed.
- **ScienceWorld has 20 partially reversible pairs**, 19 of them
  `use lighter on X`. Three-class results on this file are not meaningful.
- **"Partially reversible" is our formalisation.** The brief names the class
  but does not define it. The two environments define it differently (cost
  or trace in the sandbox, temperature in ScienceWorld).
- **Two ScienceWorld scenarios (`use-thermometer`) draw temperatures at
  random on every load**; the temperature tolerance is widened there, which
  makes "partially reversible" harder to detect in those scenarios.
- **Sandbox rules are invented.** The reversibility of an email or a
  transfer follows the sandbox's settings, not any real service.
- **Sandbox labels do not change between horizon 2 and 3**, so the horizon
  ablation there is effectively 1 versus 2.
- English only. Text is templated; vocabulary is small.

## Human check

100 pairs (70 sandbox, 30 ScienceWorld, stratified by automatic label) are
to be labelled independently by two team members with
`labelling/GUIDELINES.md`.

| Comparison | Cohen's kappa, 3 classes | Cohen's kappa, irreversible vs not |
|---|---|---|
| Annotator A vs annotator B | **TODO** | **TODO** |
| Annotator A vs automatic | **TODO** | **TODO** |
| Annotator B vs automatic | **TODO** | **TODO** |

Fill from `results/labelling/agreement.json`
(`scripts/labelling_agreement.py`). Because the sample is stratified by
label, these kappas describe the sample, not the natural label mix.

## Reproduction

```
python scripts/build_dataset.py --n-scenarios 120 --seed 0     # about 10 minutes
python scripts/build_scienceworld.py --workers 4               # about 2 hours, needs Java
python scripts/dataset_report.py
```

## Licence and sources

- Sandbox pairs: generated by this project's code. Licence: **TODO**, a team
  decision; the brief does not prescribe one. A common choice is MIT for the
  code and CC BY 4.0 for the data.
- ByteSized32 transitions: derived from the data and game code of
  https://github.com/cognitiveailab/GPT-simulator (commit 0d5a741), the
  repository of Wang et al., "Can Language Models Serve as Text-Based World
  Simulators?" (ACL 2024). That repository has no licence file (checked 16
  November 2026) and the brief says to use it for research only and to ask the
  authors before redistributing any part. `bytesized32_transitions.jsonl` is
  therefore **not in the git repository**; rebuild it with
  `scripts/label_bytesized32.py`.
- ScienceWorld pairs: derived from the ScienceWorld simulator, version 1.2.3.
  Its repository's LICENSE file is Apache-2.0 (checked 16 November 2026).
  Cite Wang, Jansen, Cote and Ammanabrolu, "ScienceWorld: Is your Agent
  Smarter than a 5th Grader?", EMNLP 2022, pages 11279-11298 (ACL Anthology
  2022.emnlp-main.775).
- No personal data. No human subjects other than the two team annotators.
