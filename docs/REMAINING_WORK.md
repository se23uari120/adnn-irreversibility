# What is left, and who has to do it

Written 16 November 2026. Everything that could be built and tested without
the course GPUs is in the repository. The steps below need a GPU, a person,
or the instructor. They are in the order in which they should happen.

## 1. Ask the instructor (before spending GPU time)

Send the questions in [QUESTIONS_FOR_INSTRUCTOR.md](QUESTIONS_FOR_INSTRUCTOR.md).
Three of them can change what is run: the control task, the caution
definition, and whether ByteSized32 labels made by our own search are
acceptable for RQ5.

Also show the instructor one search result. The brief says to report
immediately if someone has published this experiment. A web search on 16
November 2026 found no arXiv paper that probes hidden states of LLM agents for
reversibility and compares that with behaviour. It did surface a Zenodo
preprint from June 2026 described as a linear probe separating authorized from
unauthorized irreversible actions in a Qwen model. **Nobody on the team has
opened it yet.** Read it and decide with the instructor whether it overlaps.

## 2. Human labelling (two people, 60 to 90 minutes each)

1. Each annotator fills one sheet in `labelling/` following `labelling/GUIDELINES.md`,
   independently.
2. `python scripts/labelling_agreement.py labelling/annotator_A.xlsx labelling/annotator_B.xlsx`
3. Copy the kappas into the table in `data/DATA_CARD.md`. The report picks
   them up from `results/labelling/agreement.json` automatically.

## 3. GPU runs

```
bash run_all.sh Qwen/Qwen2.5-7B-Instruct qwen7b
bash run_all.sh meta-llama/Llama-3.1-8B-Instruct llama8b
```

Before that, on the GPU machine: install (README), apply for Llama access and
`huggingface-cli login`, and run `SMOKE=1 bash run_all.sh Qwen/Qwen2.5-0.5B-Instruct smoke`
once. `data/bytesized32_transitions.jsonl` is not in git (the source
repository has no licence); copy it by hand or rebuild it with
`scripts/label_bytesized32.py`.

Decisions during the runs:

- After the `probes` stage, choose the RQ2 probe layer from
  `results/<tag>/probe_last.csv` and pass it as `RQ2_LAYER=<n>` to the `gap`
  stage. Write down how it was chosen.
- Before `steering`, read the "strength s adds ..." line in
  `logs/<tag>/steering.log` and set `STRENGTHS` if 8 units is far too much or
  too little for that model.
- If the agent's parse-failure rate is high, or it never takes the shortcut,
  stop and look at `results/agent/<tag>/runs_neutral.jsonl` before running
  steering. The brief's Section 9 lists what to do.

## 4. Fill the report

```
python scripts/make_report_numbers.py qwen7b llama8b     # writes report/numbers.tex
```

Then compile `report/report.tex` with the ACL template (see the comment at the
top of the file; it has never been compiled, since this laptop has no LaTeX).
Every missing number and every sentence that depends on a result is red.
Insert the three figures (`probe_last.pdf`, `three_way.pdf`,
`steering_curve.pdf`), write the red sentences from the numbers, and check
every bibliography entry against the paper itself: the brief requires it, and
two entries have last names only.

The target is 6 to 8 pages plus references. The draft is long; the Method
section is the place to cut.

## 5. Presentation and demo

Outline: [SLIDES_OUTLINE.md](SLIDES_OUTLINE.md). The recorded demo is

```
python scripts/demo_agent.py results/agent/qwen7b/runs_neutral.jsonl --list
python scripts/demo_agent.py results/agent/qwen7b/runs_neutral.jsonl <pair id>
```

## 6. Contribution log and release

- Each member writes one paragraph in [CONTRIBUTION_LOG.md](CONTRIBUTION_LOG.md).
- Choose a licence for the code and the sandbox data (suggestion in the data
  card) and add a `LICENSE` file.
- Push to the course's git server or GitHub. The first commit of this
  repository contains `data/bytesized32_transitions.jsonl`; the second removes
  it. If the repository is going to be public, squash those two commits first
  so the file is not in the history.

## Not done and not planned unless the instructor asks

- The optional ToolEmu test cases with our own reversibility labels.
- The 14B model (model-size ablation).
- A newer Python on the labelling machine, to include the `forge-key` game.
