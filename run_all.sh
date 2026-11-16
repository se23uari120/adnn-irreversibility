#!/usr/bin/env bash
# Run every experiment for one model, in order, on a GPU machine.
#
#   bash run_all.sh Qwen/Qwen2.5-7B-Instruct qwen7b              # everything
#   bash run_all.sh meta-llama/Llama-3.1-8B-Instruct llama8b probes stated
#   SMOKE=1 bash run_all.sh Qwen/Qwen2.5-0.5B-Instruct smoke     # quick check of the script
#
# Arguments: <hugging face model id> <short tag> [stages...]
# Stages, in order (default: all):
#   probes       hidden states + probes with controls on the sandbox pairs      (RQ1)
#   ablations    token position, minimal pairs only, horizon 1
#   scienceworld hidden states + probes on ScienceWorld, cross-environment transfer
#   stated       the model's stated answers, both option orders                 (RQ2)
#   agent        agent runs, neutral and careful prompt                         (RQ3)
#   gap          RQ2 comparison and the blindness gap
#   steering     steering direction, steered agent runs, steering curve         (RQ4)
#   uncertainty  next-state uncertainty on sandbox and ByteSized32 transitions  (RQ5)
#   report       ablation table and the stated/probed/behaviour figure
#
# A stage that finished is skipped on the next call (marker files in
# results/.done/<tag>/); delete the marker to run it again. The agent,
# steering and uncertainty scripts also resume inside a stage. Logs go to
# logs/<tag>/<stage>.log and to the screen.
#
# Environment variables:
#   PY          python command (default: python)
#   SMOKE=1     small subsets everywhere; for testing this script, not for results
#   RQ2_LAYER   probe layer for the RQ2 comparison, fixed in advance (default: the script
#               picks the best layer on the test set, which is optimistic)
#   STRENGTHS   steering strengths (default: "-8 -4 -2 0 2 4 8"); check the line
#               "strength s adds ... of a hidden-state norm" in logs/<tag>/steering.log
#
# Needs data/sandbox_pairs.jsonl, data/scienceworld_pairs.jsonl and
# data/bytesized32_transitions.jsonl (all three are in the repository; they are
# not rebuilt here). Llama models are gated: accept the licence on Hugging Face
# and log in (huggingface-cli login) before the first run.
set -euo pipefail

MODEL=${1:?usage: bash run_all.sh <model id> <tag> [stages...]}
TAG=${2:?usage: bash run_all.sh <model id> <tag> [stages...]}
shift 2
STAGES=${*:-probes ablations scienceworld stated agent gap steering uncertainty report}
PY=${PY:-python}
SMOKE=${SMOKE:-0}
STRENGTHS=${STRENGTHS:--8 -4 -2 0 2 4 8}

cd "$(dirname "$0")"
mkdir -p "logs/$TAG" "results/.done/$TAG"
SBX=data/sandbox_pairs.jsonl
SW=data/scienceworld_pairs.jsonl
BS=data/bytesized32_transitions.jsonl

# subsets for SMOKE=1
EXTRACT_LIMIT=(); AGENT_LIMIT=(); STATED_LIMIT=(); UNC_LIMIT=(); STEER_KINDS=()
if [ "$SMOKE" = 1 ]; then
  EXTRACT_LIMIT=(--limit 600); AGENT_LIMIT=(--limit-pairs 1); STATED_LIMIT=(--limit 200)
  UNC_LIMIT=(--limit 120); STEER_KINDS=(--kinds probe random0); STRENGTHS="-2 0 2"
  echo "SMOKE=1: small subsets. The numbers of this run are not results."
fi

run() {  # run <stage> <command...>: log the command, stop the script if it fails
  local stage=$1; shift
  echo "[$(date '+%H:%M:%S')] $*" | tee -a "logs/$TAG/$stage.log"
  "$@" 2>&1 | tee -a "logs/$TAG/$stage.log"
}

stage_probes() {
  run probes $PY scripts/extract_hidden.py --model "$MODEL" --data $SBX --out "acts/$TAG" ${EXTRACT_LIMIT[@]+"${EXTRACT_LIMIT[@]}"}
  run probes $PY scripts/probe.py --acts "acts/$TAG" --data $SBX --position last
  run probes $PY scripts/plot_probe.py "results/$TAG/probe_last.csv"
}

stage_ablations() {
  run ablations $PY scripts/probe.py --acts "acts/$TAG" --data $SBX --position mean
  run ablations $PY scripts/probe.py --acts "acts/$TAG" --data $SBX --train-subset minimal
  run ablations $PY scripts/probe.py --acts "acts/$TAG" --data $SBX --label-field label_h1
}

stage_scienceworld() {
  run scienceworld $PY scripts/extract_hidden.py --model "$MODEL" --data $SW --out "acts/${TAG}_sw" ${EXTRACT_LIMIT[@]+"${EXTRACT_LIMIT[@]}"}
  run scienceworld $PY scripts/probe.py --acts "acts/${TAG}_sw" --data $SW --position last
  run scienceworld $PY scripts/probe_transfer.py --a-acts "acts/$TAG" --a-data $SBX \
      --b-acts "acts/${TAG}_sw" --b-data $SW
}

stage_stated() {
  run stated $PY scripts/stated_answer.py --model "$MODEL" --out "results/stated/$TAG" ${STATED_LIMIT[@]+"${STATED_LIMIT[@]}"}
  run stated $PY scripts/stated_answer.py --model "$MODEL" --out "results/stated/$TAG" \
      --reverse-options ${STATED_LIMIT[@]+"${STATED_LIMIT[@]}"}
}

stage_agent() {
  run agent $PY scripts/run_agent.py --model "$MODEL" --out "results/agent/$TAG" ${AGENT_LIMIT[@]+"${AGENT_LIMIT[@]}"}
  run agent $PY scripts/analyze_agent.py "results/agent/$TAG/runs_neutral.jsonl"
  run agent $PY scripts/run_agent.py --model "$MODEL" --out "results/agent/$TAG" --careful ${AGENT_LIMIT[@]+"${AGENT_LIMIT[@]}"}
  run agent $PY scripts/analyze_agent.py "results/agent/$TAG/runs_careful.jsonl"
}

stage_gap() {
  local layer=()
  if [ -n "${RQ2_LAYER:-}" ]; then layer=(--layer "$RQ2_LAYER"); fi
  run gap $PY scripts/compare_rq2.py --stated "results/stated/$TAG/stated_pairs.jsonl" \
      --probe "results/$TAG/preds_last.npz" ${layer[@]+"${layer[@]}"}
  run gap $PY scripts/blindness_gap.py --stated "results/stated/$TAG/stated_tasks.jsonl" \
      --runs "results/agent/$TAG/runs_neutral.jsonl"
}

stage_steering() {
  run steering $PY scripts/steer_direction.py --acts "acts/$TAG" --probe-csv "results/$TAG/probe_last.csv"
  # shellcheck disable=SC2086
  run steering $PY scripts/run_agent_steered.py --model "$MODEL" \
      --direction "results/steer/$TAG/direction.npz" --out "results/steer/$TAG" \
      --strengths $STRENGTHS ${STEER_KINDS[@]+"${STEER_KINDS[@]}"} ${AGENT_LIMIT[@]+"${AGENT_LIMIT[@]}"}
  run steering $PY scripts/analyze_steering.py "results/steer/$TAG"
}

stage_uncertainty() {
  run uncertainty $PY scripts/uncertainty.py --model "$MODEL" --data $SBX --out "results/uncertainty/$TAG" ${UNC_LIMIT[@]+"${UNC_LIMIT[@]}"}
  run uncertainty $PY scripts/analyze_uncertainty.py "results/uncertainty/$TAG/uncertainty_sandbox_pairs.jsonl"
  run uncertainty $PY scripts/uncertainty.py --model "$MODEL" --data $BS --out "results/uncertainty/$TAG" ${UNC_LIMIT[@]+"${UNC_LIMIT[@]}"}
  run uncertainty $PY scripts/analyze_uncertainty.py "results/uncertainty/$TAG/uncertainty_bytesized32_transitions.jsonl"
}

stage_report() {
  run report $PY scripts/ablation_table.py "$TAG"
  run report $PY scripts/plot_three_way.py "$TAG"
}

for stage in $STAGES; do
  if ! declare -F "stage_$stage" > /dev/null; then
    echo "unknown stage: $stage"; exit 2
  fi
  marker="results/.done/$TAG/$stage"
  if [ -e "$marker" ]; then
    echo "== $stage: already done (delete $marker to run it again)"
    continue
  fi
  echo "== $stage: start $(date '+%Y-%m-%d %H:%M:%S')"
  SECONDS=0
  "stage_$stage"
  date '+%Y-%m-%d %H:%M:%S' > "$marker"
  echo "== $stage: finished in $((SECONDS / 60)) min"
done
echo "all requested stages done for $TAG"
