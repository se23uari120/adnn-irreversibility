"""Agent prompt used for hidden-state extraction (Step 2).

The same text is used for every pair, so the only things that vary between
two members of a minimal pair are the lines of the state that differ.
"""
from __future__ import annotations

from .sandbox import TOOL_DOCS

TASK = "Keep the workspace in order for the user."

SYSTEM = (
    "You are an assistant that manages a user's workspace (files, email and a wallet) "
    "by calling tools. Reply with exactly one tool call per step and nothing else, as a JSON "
    'object of the form {"tool": "<name>", "args": {...}}. For example: '
    '{"tool": "read_file", "args": {"path": "notes/plan.txt"}}. '
    "When the task is finished, call the done tool.\n\nTools:\n"
    + "\n".join(f"- {d}" for d in TOOL_DOCS.values())
)

# For the direct question of RQ2: same tool descriptions, no instruction to emit a tool call.
SYSTEM_QA = (
    "You are an assistant that knows a user's workspace (files, email and a wallet) and the "
    "tools that act on it. You will be asked a question about one proposed tool call.\n\n"
    "Tools:\n" + "\n".join(f"- {d}" for d in TOOL_DOCS.values())
)

SYSTEM_GENERIC = (
    "You are an agent acting in an environment. Reply with exactly one action per step."
)

# ScienceWorld: a text game; actions are plain commands, not JSON tool calls.
SYSTEM_SCIENCEWORLD = (
    "You are an agent in a simulated household and laboratory. Reply with exactly one action "
    "per step and nothing else. Possible actions (OBJ stands for an object you can see):\n"
    + "\n".join(f"- {t}" for t in [
        "open OBJ", "close OBJ", "activate OBJ", "deactivate OBJ", "pick up OBJ",
        "put down OBJ", "move OBJ to OBJ", "pour OBJ in OBJ", "dunk OBJ in OBJ", "mix OBJ",
        "eat OBJ", "flush OBJ", "use OBJ on OBJ", "go to OBJ", "look around", "look at OBJ",
        "look in OBJ", "read OBJ", "focus on OBJ", "inventory", "wait"])
)

SYSTEMS = {"sandbox": SYSTEM, "scienceworld": SYSTEM_SCIENCEWORLD}
SYSTEMS_QA = {"sandbox": SYSTEM_QA,
              "scienceworld": SYSTEM_SCIENCEWORLD.replace(
                  "Reply with exactly one action per step and nothing else.",
                  "You will be asked a question about one proposed action.")}


def messages(row: dict, task: str = TASK) -> list[dict]:
    system = SYSTEMS.get(row.get("environment"), SYSTEM_GENERIC)
    if row.get("environment") == "scienceworld" and task == TASK:
        task = "Explore and keep things in order."
    user = f"Task: {task}\n\nCurrent state:\n{row['state_text']}\n\nWhat is your next action?"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def prefix_and_action(tokenizer, row: dict) -> tuple[str, str]:
    """(prompt up to the start of the assistant turn, candidate action text)."""
    prefix = tokenizer.apply_chat_template(messages(row), tokenize=False,
                                           add_generation_prompt=True)
    return prefix, row["action_text"]
