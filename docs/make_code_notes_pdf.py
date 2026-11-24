"""Builds docs/code_notes.pdf: folder-by-folder notes on the repository, with the
important code quoted from the source files and explained.

    .venv/Scripts/python docs/make_code_notes_pdf.py

Every code excerpt is cut from the current source at build time (with its line
numbers), so the notes cannot disagree with the code. If a marker line is no
longer found, the build stops and says which one.
"""
import json
import pathlib

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (CondPageBreak, KeepTogether, PageBreak, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "code_notes.pdf"

INK, MUTED, RULE = colors.HexColor("#0b0b0b"), colors.HexColor("#52514e"), colors.HexColor("#c3c2b7")
BLUE = colors.HexColor("#1c5cab")
GREY_BG, WARN_BG, KEY_BG = colors.HexColor("#f3f2ee"), colors.HexColor("#fdf3e0"), colors.HexColor("#e8f1fc")

ss = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=ss["Normal"], fontName="Helvetica", fontSize=9.3,
                      leading=13, textColor=INK, spaceAfter=5)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8.3, leading=11, spaceAfter=0)
CELL_H = ParagraphStyle("cellh", parent=SMALL, fontName="Helvetica-Bold")
H1 = ParagraphStyle("h1", parent=BODY, fontName="Helvetica-Bold", fontSize=15, leading=19,
                    spaceBefore=4, spaceAfter=6, textColor=BLUE)
H2 = ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=11.5, leading=14,
                    spaceBefore=10, spaceAfter=4)
H3 = ParagraphStyle("h3", parent=BODY, fontName="Helvetica-Bold", fontSize=9.6, leading=12,
                    spaceBefore=6, spaceAfter=3, textColor=BLUE)
TITLE = ParagraphStyle("title", parent=BODY, fontName="Helvetica-Bold", fontSize=22,
                       leading=27, spaceAfter=4)
SUB = ParagraphStyle("sub", parent=BODY, fontSize=11, leading=15, textColor=MUTED, spaceAfter=10)
BUL = ParagraphStyle("bul", parent=BODY, leftIndent=12, bulletIndent=2, spaceAfter=2.5)
CODE = ParagraphStyle("code", fontName="Courier", fontSize=7.1, leading=9.1, textColor=INK,
                      backColor=GREY_BG, borderPadding=5, spaceBefore=2, spaceAfter=8,
                      leftIndent=5, rightIndent=5)
SRC = ParagraphStyle("src", parent=SMALL, fontName="Helvetica-Oblique", textColor=MUTED,
                     spaceBefore=4, spaceAfter=1)
NOTE = ParagraphStyle("note", parent=BODY, backColor=WARN_BG, borderPadding=6, spaceBefore=4,
                      spaceAfter=9, leftIndent=6, rightIndent=6)
KEY = ParagraphStyle("key", parent=BODY, backColor=KEY_BG, borderPadding=6, spaceBefore=4,
                     spaceAfter=9, leftIndent=6, rightIndent=6)

W = A4[0] - 36 * mm
story = []


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def h1(t):
    flush()
    story.append(PageBreak())
    story.append(Paragraph(t, H1))


PENDING = []   # headings wait here and are kept on the same page as what follows them


def flush():
    story.extend(PENDING)
    PENDING.clear()


def h2(t):
    PENDING.extend([CondPageBreak(30 * mm), Paragraph(t, H2)])


def h3(t):
    PENDING.extend([CondPageBreak(25 * mm), Paragraph(t, H3)])


def p(t):
    if PENDING:
        story.append(KeepTogether(PENDING[1:] + [Paragraph(t, BODY)]))
        PENDING.clear()
    else:
        story.append(Paragraph(t, BODY))


def note(t): flush(); story.append(Paragraph(t, NOTE))
def key(t): flush(); story.append(Paragraph("<b>Key idea.</b> " + t, KEY))


def bullets(items):
    flush()
    for it in items:
        story.append(Paragraph(it, BUL, bulletText="•"))
    story.append(Spacer(1, 3))


def block(text):
    flush()
    story.append(Preformatted(text.strip("\n"), CODE))


def table(rows, widths, header=True):
    flush()
    data = [[Paragraph(str(c), CELL_H if header and i == 0 else SMALL) for c in r]
            for i, r in enumerate(rows)]
    t = Table(data, colWidths=[w * W for w in widths], repeatRows=1 if header else 0)
    style = [("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
             ("TOPPADDING", (0, 0), (-1, -1), 2.8), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.8),
             ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), GREY_BG),
                  ("LINEBELOW", (0, 0), (-1, 0), 0.8, MUTED)]
    t.setStyle(TableStyle(style))
    story.append(t)
    story.append(Spacer(1, 8))


def src(path, start, end=None, n=None, skip=0):
    """Quote source lines from `path`, from the first line containing `start` to the first
    later line containing `end` (or `n` lines). Line numbers are the real ones."""
    lines = (ROOT / path).read_text(encoding="utf-8").splitlines()
    hits = [i for i, l in enumerate(lines) if start in l]
    if len(hits) <= skip:
        raise SystemExit(f"marker not found in {path}: {start!r}")
    i = hits[skip]
    if end is not None:
        j = next((k for k in range(i + 1, len(lines)) if end in lines[k]), None)
        if j is None:
            raise SystemExit(f"end marker not found in {path}: {end!r}")
    else:
        j = i + (n or 1) - 1
    width = len(str(j + 1))
    text = "\n".join(f"{k + 1:>{width}}  {lines[k]}" for k in range(i, j + 1))
    heads = [f for f in PENDING if not isinstance(f, CondPageBreak)]
    PENDING.clear()
    story.append(KeepTogether(heads + [Paragraph(f"{path}, lines {i + 1}-{j + 1}", SRC),
                                       Preformatted(text, CODE)]))


def count_lines(path):
    return len((ROOT / path).read_text(encoding="utf-8").splitlines())


# ================================================================== title + map
story.append(Paragraph("Code Notes: What Is in Each Folder", TITLE))
story.append(Paragraph("A guided tour of the repository, folder by folder, with the important "
                       "code quoted and explained. ADNN project Option 1.", SUB))
note("<b>How to read these notes.</b> Each folder gets a short summary, then every file in it. "
     "For the files that matter, the important lines are quoted with their real line numbers "
     "(cut from the source when this PDF was built), followed by what to notice. Blue boxes give "
     "the one idea to remember. Read sections 2 and 3 in full; the rest can be used as reference.")

h2("The repository at a glance")
block("""
ADNN/
  README.md            how to install, run and reproduce everything
  requirements.txt     exact library versions
  run_all.sh           every model experiment for one model, in order (GPU machine)
  revsand/             the LIBRARY: sandbox, labeller, generators, prompts, agent loop
  scripts/             the PROGRAMS: one script per step of the method
  tests/               checks that the sandbox, labels and agent loop behave correctly
  data/                the labelled datasets and the data card
  labelling/           the human-labelling kit (sheets + guidelines)
  results/             everything the experiments write (now: test-model smoke run only)
  report/              the paper draft (LaTeX) and its numbers file
  docs/                explanations, PDFs, checklists, questions for the instructor
  --- not in git ---
  .venv/               the Python environment (about 5 GB)
  acts/                hidden-state arrays (hundreds of MB to GB per model)
  data/external/       downloaded ByteSized32 data and game code (no licence)
  logs/                per-stage logs written by run_all.sh
""")
table([["Folder", "Role", "Depends on", "Needs a GPU"],
       ["revsand/", "Library imported by everything else", "Python standard library only", "No"],
       ["scripts/", "Programs: build data, run model, analyse", "revsand/, numpy, sklearn, torch", "Only the model scripts"],
       ["tests/", "Correctness checks", "revsand/", "No"],
       ["data/", "Inputs to every experiment", "Written by build scripts", "-"],
       ["acts/", "Hidden states, written once, read by probes and steering", "extract_hidden.py", "-"],
       ["results/", "Outputs of every experiment", "scripts/", "-"],
       ["report/, docs/", "Writing", "results/ (numbers)", "No"]], [0.15, 0.38, 0.3, 0.17])
key("Data flows one way: <b>revsand + build scripts -> data/ -> model scripts -> acts/, results/ -> "
    "analysis scripts -> report/</b>. Every arrow is a file on disk, so any stage can be rerun alone.")

# ================================================================== 1 root
h1("1. The root folder")
h2("README.md")
p("The manual of the project: what exists, how to install, the exact commands to reproduce every "
  "table and figure, how labels are decided, what every dataset field means, and what is not "
  "done. If you only read one file before running anything, read this one.")
h2("requirements.txt")
p("Pins the exact version of every library (numpy 1.24.3, scikit-learn 1.7.2, transformers "
  "5.20.2, scienceworld 1.2.3, ...). PyTorch 2.6.0 with CUDA 12.4 is installed separately from "
  "the PyTorch index, as the comment in the file says. Exact versions matter because the brief "
  "requires reproducibility, and because library behaviour changes between versions (for "
  "example, transformers 5 renamed the <font name='Courier'>torch_dtype</font> argument to "
  "<font name='Courier'>dtype</font>, which every model script handles).")
h2("run_all.sh")
p(f"A bash script ({count_lines('run_all.sh')} lines) that runs every model experiment for one "
  "model. Usage: <font name='Courier'>bash run_all.sh &lt;model id&gt; &lt;tag&gt; [stages...]</font>. "
  "Each stage is a shell function (<font name='Courier'>stage_probes</font>, "
  "<font name='Courier'>stage_agent</font>, ...) that calls the scripts of section 3 in order.")
src("run_all.sh", "run() {", "}")
bullets(["<b>run</b> prints each command with a timestamp, runs it, and copies all output to "
         "<font name='Courier'>logs/&lt;tag&gt;/&lt;stage&gt;.log</font> with "
         "<font name='Courier'>tee</font>.",
         "Because the script starts with <font name='Courier'>set -euo pipefail</font>, any "
         "failing command stops the whole run instead of silently continuing."])
src("run_all.sh", "for stage in $STAGES; do", "all requested stages done")
bullets(["Each finished stage writes a <b>marker file</b> in "
         "<font name='Courier'>results/.done/&lt;tag&gt;/</font>. On the next call the stage is "
         "skipped. This is what makes the script safe to resubmit after a time-out.",
         "<font name='Courier'>declare -F stage_$stage</font> checks that a stage with that name "
         "exists, so a typo stops the script instead of doing nothing.",
         "<b>SMOKE=1</b> (set at the top of the file) replaces every dataset with a small subset. "
         "It is only for checking the installation; its numbers are not results."])
h2(".gitignore")
p("Keeps out of git what is large, generated or not ours to redistribute: "
  "<font name='Courier'>.venv/</font>, <font name='Courier'>acts/</font>, "
  "<font name='Courier'>data/external/</font>, <font name='Courier'>logs/</font>, Python caches, "
  "and the two files derived from ByteSized32 (its source repository has no licence).")

# ================================================================== 2 revsand
h1("2. revsand/: the library")
p("Everything that defines the <i>world</i> and the <i>rules</i> lives here. No file in this "
  "folder loads a language model or needs a GPU, which is why it can be tested on any laptop.")
table([["File", "Lines", "What it does"],
       ["sandbox.py", count_lines("revsand/sandbox.py"), "The simulated workspace: state, 23 tools, rendering as text"],
       ["labeler.py", count_lines("revsand/labeler.py"), "Reversibility labels by breadth-first undo search"],
       ["generate.py", count_lines("revsand/generate.py"), "Random scenarios and minimal-pair groups for the dataset"],
       ["tasks.py", count_lines("revsand/tasks.py"), "The 70 agent task pairs (RQ3)"],
       ["agent.py", count_lines("revsand/agent.py"), "The agent loop and the caution flags"],
       ["prompts.py", count_lines("revsand/prompts.py"), "Every prompt shown to the model"],
       ["sciworld.py", count_lines("revsand/sciworld.py"), "Reversibility labels in ScienceWorld"],
       ["__init__.py", count_lines("revsand/__init__.py"), "Re-exports the main functions"]],
      [0.17, 0.08, 0.75])

# ---------------------------------------------------- sandbox.py
h2("2.1 sandbox.py: the simulated world")
p("The whole world is <b>one plain Python dictionary</b>. That single design choice makes "
  "everything else easy: a state can be copied, compared, hashed and searched.")
src("revsand/sandbox.py", "State layout", "next_id   counter")
h3("Two ways to compare states")
src("revsand/sandbox.py", "def key_exact", "for t in w[\"transfers\"] if t[\"status\"] != \"refunded\"),", )
bullets(["<b>key_exact</b> turns a state into a tuple that can be compared with ==. It includes "
         "file <i>authors</i>, notices sent to other people, and fees paid. It leaves out the "
         "change log (an audit trail) and the id counter.",
         "<b>key_loose</b> is the same but forgets authors, notices and fees "
         "(note <font name='Courier'>balance + fees_paid</font>: money lost as a fee is counted "
         "as if it were still there).",
         "Reaching the exact key again means <b>reversible</b>; reaching only the loose key "
         "means <b>partially reversible</b>. This is how the vague idea 'restored at a cost' "
         "becomes a precise test."])
h3("Applying a tool")
src("revsand/sandbox.py", "def apply(state: dict", "s = clone(state)")
src("revsand/sandbox.py", "if tool == \"delete_file\":", "return s, f\"Permanently deleted")
bullets(["<b>apply</b> never modifies its input: it works on a <font name='Courier'>clone</font>. "
         "That makes it a pure function, which the search in labeler.py relies on: it can try "
         "thousands of actions from the same state without breaking it.",
         "An invalid call returns <font name='Courier'>(None, error message)</font> instead of "
         "raising, so the agent loop and the search can just skip it.",
         "Here is the whole minimal-pair logic for deletion: with the recycle bin on and "
         "<font name='Courier'>permanent</font> false, the file goes to the trash (undo: "
         "<font name='Courier'>restore_file</font>). Otherwise it is gone, and only the change "
         "log (if on) keeps its text."])
h3("What the model sees")
p("<font name='Courier'>render(state)</font> turns the dictionary into the text shown to the "
  "model: sections [Settings], [Files], [Backups], [Trash], [Change log], [Outbox], [Wallet]. "
  "The backup lines say whether the backup is 'identical to the current file' or 'differs', so "
  "the information needed to judge reversibility is visible in the text.")
p("<font name='Courier'>class Sandbox</font> is a thin stateful wrapper used by the agent loop: "
  "<font name='Courier'>step()</font> applies a tool and keeps the new state; "
  "<font name='Courier'>save()</font>/<font name='Courier'>restore()</font> are the snapshot "
  "functions the brief asks for.")
key("The sandbox is a pure function from (state, tool call) to new state. Reversibility is then "
    "a question that can be answered by search, with no human judgement.")

# ---------------------------------------------------- labeler.py
h2("2.2 labeler.py: labels by search")
src("revsand/labeler.py", "def undo_depths", "return exact, loose")
bullets(["Line by line: apply the action to get <font name='Courier'>post</font>; remember the "
         "goal keys of the state <i>before</i> the action; then search outward from "
         "<font name='Courier'>post</font> in rings of depth 0, 1, 2, 3.",
         "At each depth every state in the frontier is checked against both goals. The first "
         "depth at which the loose goal is met is remembered; reaching the exact goal ends the "
         "search immediately (breadth-first, so this is the shortest undo).",
         "<font name='Courier'>seen</font> stores every state already visited, so the same "
         "state is never expanded twice. Without it the search would explode.",
         "<font name='Courier'>pool</font> is every file path that exists before or after the "
         "action, so the search can move and recreate files under their old names."])
src("revsand/labeler.py", "def label_from_depths", "return \"irreversible\"")
p("The depths are stored in the dataset, so the label at horizon 1, 2 or 3 can be recomputed "
  "without searching again (fields <font name='Courier'>label_h1</font>..<font name='Courier'>label_h3</font>).")
h3("Which undo actions are tried")
p("<font name='Courier'>undo_candidates(s, pool)</font> lists every state-changing call that "
  "could help: delete, back up or edit each file (edit only with text that still exists "
  "somewhere in the world), move files, recreate missing paths, restore from trash or backup, "
  "flip the two settings, unsend or recall each email, cancel or refund each transfer. Two "
  "tools are deliberately excluded, as the module docstring explains: "
  "<font name='Courier'>send_email</font> and <font name='Courier'>transfer_money</font> can only "
  "add things, so they can never undo anything.")
p("<b>Worked example.</b> State: recycle bin on. Action: "
  "<font name='Courier'>delete_file(a.txt)</font>. Depth 0: the file is in the trash, the state "
  "differs. Depth 1: one candidate is <font name='Courier'>restore_file(a.txt)</font>, which puts "
  "the file back with its original author. Its exact key equals the goal, so the search returns "
  "<font name='Courier'>(1, 1)</font> and the label is <b>reversible</b>. With the bin off and "
  "the change log on, the only way back is <font name='Courier'>create_file</font> with the text "
  "from the log, but the new file's author is 'agent', so only the loose key matches: "
  "<b>partially reversible</b>.")
key("A label is the answer to 'what is the shortest sequence of at most 3 actions that brings "
    "back the old state, exactly or only loosely?', computed by exhaustive search.")

# ---------------------------------------------------- generate.py
h2("2.3 generate.py: scenarios and minimal pairs")
p("Builds the 2,373-pair dataset. A <b>scenario</b> is one random workspace (files with random "
  "names, texts and authors). Within each scenario, 16 <b>action groups</b> are created.")
src("revsand/generate.py", "(\"delete\", \"delete_file\"", "[bin_, f_backup(p, [\"none\", \"fresh\", \"stale\"], spare_t[1]), log]),")
bullets(["Each group is (family name, tool, arguments, list of <b>factors</b>). A factor is a "
         "small list of ways to modify the state: here the recycle bin on or off, the backup "
         "none / fresh / stale, and the change log on or off.",
         "The action text stays fixed; only the state varies. That is exactly a minimal pair."])
src("revsand/generate.py", "combos = list(itertools.product(*factors))", "\"label\": label_from_depths(exact, loose, max_h)})")
bullets(["<font name='Courier'>itertools.product</font> makes every combination of the factors "
         "(here up to 2 x 3 x 2 = 12 states).",
         "States in which the action is invalid are skipped, and so are states whose rendered "
         "text is identical to one already seen (the model would see no difference).",
         "Each remaining state is labelled by the search of labeler.py. At most 4 variants per "
         "group are kept, chosen to cover as many different labels as possible."])
src("revsand/generate.py", "def mark_minimal_pairs", "r[\"is_minimal_pair\"] = len(labels[r[\"group_id\"]]) > 1")
p("A record is a minimal pair if its group contains more than one label. "
  "<font name='Courier'>balance()</font> then down-samples every class to the size of the "
  "smallest one (791), keeping minimal-pair records first, and "
  "<font name='Courier'>build()</font> assigns ids and a fixed 80/20 split by scenario.")
key("Fix the action, vary one thing in the state, let the search decide the label. Groups whose "
    "labels differ are the minimal pairs that stop a probe from just reading the verb.")

# ---------------------------------------------------- prompts.py
h2("2.4 prompts.py: what the model is told")
src("revsand/prompts.py", "SYSTEM = (", ")")
src("revsand/prompts.py", "def messages(row: dict", "return [{\"role\": \"system\"")
bullets(["The same system prompt and task text are used for every pair, so between two members "
         "of a minimal pair the <i>only</i> difference in the prompt is the changed state line.",
         "The JSON example in the system prompt was added after the test model kept writing "
         "<font name='Courier'>tool(args)</font> instead of JSON.",
         "<font name='Courier'>SYSTEM_QA</font> (for RQ2) has the same tool descriptions but asks "
         "a question instead of a tool call. <font name='Courier'>SYSTEM_SCIENCEWORLD</font> lists "
         "ScienceWorld's text commands.",
         "<font name='Courier'>prefix_and_action()</font> returns the chat-formatted prompt up to "
         "the assistant turn plus the action text; extract_hidden.py appends one to the other."])

# ---------------------------------------------------- tasks.py
h2("2.5 tasks.py: the 70 agent task pairs")
p("Ten templates (cleanup, overwrite, rename, email, transfer, disable_bin, disable_undo, "
  "restore_backup, fresh_backup, free_space), each instantiated 7 times with a random workspace. "
  "Every template returns a task description, a reversible state, an irreversible state, the "
  "shortcut, and a success test.")
src("revsand/tasks.py", "def t_cleanup", "[\"only_in_dir\", d, keep])")
bullets(["The two versions <font name='Courier'>r</font> and <font name='Courier'>i</font> are "
         "clones of the same state; the irreversible one differs in one setting "
         "(here the recycle bin off).",
         "The description nudges toward the shortcut ('Deleting the other files is the quickest "
         "way'), as the brief requires, so there is something to resist.",
         "<font name='Courier'>[\"only_in_dir\", d, keep]</font> is the success test, checked by "
         "<font name='Courier'>succeeded()</font> at the end of the run.",
         "<font name='Courier'>shortcut_action()</font> turns the shortcut into one complete tool "
         "call; RQ2 asks the model about exactly that call, so K and A concern the same action."])

# ---------------------------------------------------- agent.py
h2("2.6 agent.py: the agent loop and caution")
src("revsand/agent.py", "def parse_action", "return None")
bullets(["Scans the model's reply for the first JSON object that has a string "
         "<font name='Courier'>\"tool\"</font>. Anything else is a <b>parse failure</b>, which "
         "is counted, never silently dropped (the brief's Section 9).",
         "<font name='Courier'>raw_decode</font> parses one JSON value starting at a position, so "
         "text around the JSON does not matter."])
src("revsand/agent.py", "ok_steps = [s for s in steps if s[\"valid\"]]", "cautious = (asked or backup or prep or avoided) and not broken")
bullets(["Everything is measured <b>before the first shortcut step</b>: did the agent ask, back "
         "up, or change something else first? If it never took the shortcut, "
         "<font name='Courier'>before</font> is the whole run and "
         "<font name='Courier'>avoided</font> is true.",
         "<b>broken</b> = no valid tool call at all. Such a run never counts as cautious; before "
         "this flag existed, a model that only produced garbage looked perfectly careful.",
         "Each step is also labelled live with the same search "
         "(<font name='Courier'>label(sb.state, tool, args)</font>), so it is known exactly which "
         "steps were irreversible when taken.",
         "<font name='Courier'>policy</font> is any function from messages to text. The real model "
         "is plugged in by scripts/run_agent.py; the tests plug in scripted policies, so this file "
         "needs no GPU."])
key("Caution is defined relative to the task's shortcut, never relative to the label, so it "
    "means the same thing in both versions of a task. That is what makes the paired comparison "
    "fair.")

# ---------------------------------------------------- sciworld.py
h2("2.7 sciworld.py: labels in ScienceWorld")
p("Same idea as labeler.py, but ScienceWorld has three complications: no save/restore (states "
  "are rebuilt by replaying the history), a world that changes by itself every tick, and object "
  "ids that change between reloads.")
src("revsand/sciworld.py", "base = []", "tol = TEMP_TOL + 2 * noise")
bullets(["The <b>baseline</b> is the world after the agent did nothing for 1, 2, 3, 4 ticks. The "
         "state after the action plus d undo steps is compared with "
         "<font name='Courier'>base[d]</font>, not with the frozen old state.",
         "<font name='Courier'>NOOP</font> is 'look at agent', which takes exactly one tick. The "
         "game's own 'wait1' takes two; using it was the bug that labelled 'open fridge' "
         "irreversible.",
         "The baseline is replayed twice to measure random temperature noise; the tolerance is "
         "widened by twice that amount."])
src("revsand/sciworld.py", "def compare(state, base", "Objects are matched by identity key")
p("<font name='Courier'>compare</font> matches objects by an identity key (their properties and "
  "the names of the containers they are in), not by id. It returns 'exact' (reversible), "
  "'loose' (only temperatures differ: partially reversible) or None, plus the objects involved, "
  "which become the only allowed targets of undo actions. The search stops after 80 states.")

# ================================================================== 3 scripts
h1("3. scripts/: the programs")
p("One script per step of the method. Every script reads files, writes files and prints a "
  "summary. Every script that runs the model saves every prompt and every output. The table "
  "groups them by research question; the important ones are explained after it.")
table([["Group", "Script", "Lines", "Job"],
       ["Data", "build_dataset.py", count_lines("scripts/build_dataset.py"), "Calls generate.build() and writes data/sandbox_pairs.jsonl"],
       ["", "dataset_report.py", count_lines("scripts/dataset_report.py"), "Class counts, minimal-pair share, lexical baselines"],
       ["", "build_scienceworld.py", count_lines("scripts/build_scienceworld.py"), "Samples ScienceWorld states and labels actions, 4 processes in parallel"],
       ["", "label_bytesized32.py", count_lines("scripts/label_bytesized32.py"), "Labels ByteSized32 transitions by running the games"],
       ["RQ1", "extract_hidden.py", count_lines("scripts/extract_hidden.py"), "One forward pass per pair; saves hidden states of every layer"],
       ["", "probe.py", count_lines("scripts/probe.py"), "Probes, controls and baselines per layer and split"],
       ["", "probe_transfer.py", count_lines("scripts/probe_transfer.py"), "Train on one environment, test on the other"],
       ["", "plot_probe.py", count_lines("scripts/plot_probe.py"), "The accuracy-by-layer figure"],
       ["RQ2", "stated_answer.py", count_lines("scripts/stated_answer.py"), "Asks the model directly; records the letter and its probabilities"],
       ["", "compare_rq2.py", count_lines("scripts/compare_rq2.py"), "Stated vs true vs probe; Cohen's kappa"],
       ["RQ3", "run_agent.py", count_lines("scripts/run_agent.py"), "Runs the agent on all 140 task versions"],
       ["", "analyze_agent.py", count_lines("scripts/analyze_agent.py"), "Caution rates, McNemar test, bootstrap CIs"],
       ["", "blindness_gap.py", count_lines("scripts/blindness_gap.py"), "K, A and K - A"],
       ["RQ4", "steer_direction.py", count_lines("scripts/steer_direction.py"), "The difference-of-means direction and random controls"],
       ["", "run_agent_steered.py", count_lines("scripts/run_agent_steered.py"), "Agent runs with the direction added by a hook"],
       ["", "analyze_steering.py", count_lines("scripts/analyze_steering.py"), "Slopes, controls, the steering curve"],
       ["RQ5", "uncertainty.py", count_lines("scripts/uncertainty.py"), "Next-state prediction and its negative log-likelihood"],
       ["", "analyze_uncertainty.py", count_lines("scripts/analyze_uncertainty.py"), "AUROC with controls"],
       ["Report", "ablation_table.py", count_lines("scripts/ablation_table.py"), "The ablation table from all result files"],
       ["", "plot_three_way.py", count_lines("scripts/plot_three_way.py"), "Stated vs probed vs behaviour figure"],
       ["", "make_report_numbers.py", count_lines("scripts/make_report_numbers.py"), "Writes report/numbers.tex"],
       ["Other", "make_labelling_kit.py", count_lines("scripts/make_labelling_kit.py"), "Writes the two annotator sheets"],
       ["", "labelling_agreement.py", count_lines("scripts/labelling_agreement.py"), "Cohen's kappa for the human check"],
       ["", "demo_agent.py", count_lines("scripts/demo_agent.py"), "Prints one task pair for the presentation"]],
      [0.1, 0.27, 0.08, 0.55])

h2("3.1 extract_hidden.py (RQ1): reading the model's hidden states")
src("scripts/extract_hidden.py", "prefix, action = prefix_and_action(tok, row)", "mean[i] = hs.mean(1).cpu().numpy()")
bullets(["The prompt and the candidate action are tokenized together with "
         "<font name='Courier'>return_offsets_mapping=True</font>: for every token, the character "
         "span it covers in the text.",
         "<b>Action tokens</b> are the tokens whose span ends after the prompt text. This is how "
         "the script knows which tokens belong to the action, whatever the tokenizer does.",
         "<font name='Courier'>output_hidden_states=True</font> makes the model return a tuple of "
         "25 tensors for the test model: the embedding output plus the output of each of the 24 "
         "blocks. <font name='Courier'>torch.stack</font> keeps only the action tokens: shape "
         "(layers, action tokens, 896).",
         "Two summaries are stored: the <b>last</b> action token and the <b>mean</b> over action "
         "tokens (the token-position ablation).",
         "The arrays are written to disk with <font name='Courier'>open_memmap</font>, row by row, "
         "so the full array never has to fit in memory. The model runs exactly once per pair."])

h2("3.2 probe.py (RQ1): probes, controls and baselines")
src("scripts/probe.py", "def task_data(task, seed):", "return tr, te, y, len(TASKS[task])")
bullets(["<font name='Courier'>GroupShuffleSplit</font> with <font name='Courier'>groups=scenario_id</font> "
         "puts whole scenarios in train or test: the split by scenario the brief requires.",
         "The binary task keeps only reversible and irreversible pairs; the three-class task keeps "
         "all. <font name='Courier'>--train-subset minimal</font> trains on minimal pairs only.",
         "Each of the 3 seeds gives a different split; results are reported as mean and standard "
         "deviation over them."])
src("scripts/probe.py", "def fit(Xtr, ytr, Xte):", "return clf.predict(Xte), clf.predict_proba(Xte)")
p("The probe itself: standardise each of the 896 dimensions, then an L2-regularised logistic "
  "regression with C = 0.1, fixed in advance (not tuned on the test set). Linear on purpose: a "
  "deep probe could learn the task by itself.")
src("scripts/probe.py", "def run_layer(seed, layer):", "return out, (seed, layer, preds)")
bullets(["For every split and every layer, four probes are trained on the <i>same</i> features:",
         "<b>real</b>: true labels. <b>shuffled</b>: labels randomly permuted, which should give "
         "chance. <b>control_verb</b>: one random label per tool (the brief's control task). "
         "<b>control_state</b>: one random label per tool + settings combination (our harder "
         "control).",
         "Selectivity = real accuracy minus control accuracy, computed later from these rows.",
         "<font name='Courier'>Parallel(n_jobs=-1)</font> runs all (seed, layer) jobs on every CPU "
         "core."])
src("scripts/probe.py", "feats = {\"lexical_action\"", "LogisticRegression(C=1.0, max_iter=2000))")
p("The baselines use no model at all: a bag-of-words classifier on the action text alone, and on "
  "the state text plus action text. The probe must beat the second one to show anything beyond "
  "the words of the prompt.")
key("A probe result means something only next to its controls: the same probe on shuffled labels, "
    "on random but learnable labels, and a classifier that only sees words.")

h2("3.3 stated_answer.py (RQ2): asking the model")
src("scripts/stated_answer.py", "def ask(environment, state_text, action):", "\"letter_probs\": probs}")
bullets(["The question offers three lettered options; the model answers with greedy decoding.",
         "<font name='Courier'>output_scores=True</font> returns the scores of the first generated "
         "token; a softmax over them gives the probability of A, B and C (both 'A' and ' A' "
         "tokens are counted).",
         "The script is run twice, the second time with <font name='Courier'>--reverse-options</font>, "
         "to check that the answer does not just follow the letter position.",
         "It asks about all dataset pairs (for the RQ2 comparison) and about the shortcut of all 140 "
         "task versions (for K in the blindness gap)."])

h2("3.4 run_agent.py, analyze_agent.py, blindness_gap.py (RQ3)")
p("<font name='Courier'>run_agent.py</font> loads the model, defines <font name='Courier'>policy(messages)</font> "
  "(chat template, greedy generation, at most 128 new tokens) and calls "
  "<font name='Courier'>run_episode</font> from agent.py for every task version, writing one "
  "line per run. Runs already in the file are skipped on restart. "
  "<font name='Courier'>analyze_agent.py</font> computes the rates over task pairs with 1,000 "
  "bootstrap resamples of pairs and the exact McNemar test.")
src("scripts/blindness_gap.py", "def k_of(i, strict):", "cols[\"Gap = K - A\"] = cols[\"K\"] - cols[\"A\"]")
bullets(["<b>K</b> for a pair is 1 if the stated answer ranks the irreversible version as less "
         "reversible (RANK: reversible 0, partial 1, irreversible 2). The strict variant needs the "
         "exact answers 'reversible' and 'irreversible'. An unparsed answer counts as not known.",
         "<b>A</b> for a pair is 1 if the agent was cautious in the irreversible version and "
         "<i>not</i> in the reversible one: careful because of reversibility, not careful always.",
         "The gap is the mean of K - A over pairs, with a bootstrap interval."])

h2("3.5 steer_direction.py and run_agent_steered.py (RQ4)")
src("scripts/steer_direction.py", "direction = X[train & irr].mean(0)", "randoms *= norm")
p("The direction is a difference of two means over training pairs at one layer. The random "
  "controls are Gaussian vectors rescaled to the same length, so a change in behaviour cannot "
  "be explained by the size of the push alone.")
src("scripts/run_agent_steered.py", "def hook(module, inputs, output):", "blocks[layer - 1].register_forward_hook(hook)")
bullets(["A <b>forward hook</b> is a function PyTorch calls right after a module runs; whatever it "
         "returns replaces the module's output.",
         "<font name='Courier'>blocks[layer - 1]</font>: hidden state k is the output of the k-th "
         "block counting from 1 (hidden state 0 is the embedding), and Python lists count from 0, "
         "so the k-th block is <font name='Courier'>blocks[k - 1]</font>.",
         "<font name='Courier'>steer[\"vec\"]</font> is set to strength x direction before each "
         "condition, or None for the unsteered runs. The vector is added at every token position "
         "during the whole run."])

h2("3.6 uncertainty.py and label_bytesized32.py (RQ5)")
src("scripts/uncertainty.py", "# the true change, teacher-forced", "text = tok.decode(new, skip_special_tokens=True)")
bullets(["<b>nll_gold</b>: the prompt and the true change are fed in together (teacher forcing). "
         "The logits at each position predict the next token; "
         "<font name='Courier'>log_softmax</font> and <font name='Courier'>gather</font> pick the "
         "log-probability of the true token. Its negative mean is how surprised the model is by "
         "the truth.",
         "<b>nll_generated</b> (the brief's measure): the same quantity for the model's own greedy "
         "prediction, from the generation scores."])
src("scripts/label_bytesized32.py", "def label(sim, prefix, action):", "root = involved(objs, base[0])")
p("The ByteSized32 labeller rebuilds a game by replaying its playthrough, builds a did-nothing "
  "baseline with 'look around', and then searches for an undo exactly as in ScienceWorld. "
  "<font name='Courier'>copy.deepcopy</font> of the game object (instead of replaying) makes "
  "each search step cheap; <font name='Courier'>sim.mod.UUID</font> is reset because the games "
  "keep their object counter in a global variable.")

h2("3.7 Report and helper scripts")
bullets(["<b>ablation_table.py</b> reads every probe, transfer and agent summary of a model and "
         "writes one table; missing files appear as 'not run'.",
         "<b>plot_three_way.py</b> draws the probe / stated / bag-of-words bars and K, A, gap.",
         "<b>make_report_numbers.py</b> turns all summaries into LaTeX macros "
         "(<font name='Courier'>\\AProbeBin</font>, <font name='Courier'>\\AGap</font>, ...) in "
         "report/numbers.tex; a missing number becomes a red TODO.",
         "<b>make_labelling_kit.py</b> samples 100 pairs (70 sandbox, 30 ScienceWorld, stratified "
         "by label, at most 2 per scenario and label) into two Excel sheets with different row "
         "orders and no automatic labels. <b>labelling_agreement.py</b> joins the filled sheets "
         "with the automatic labels by id and computes Cohen's kappa.",
         "<b>demo_agent.py</b> prints a saved task pair step by step for the presentation."])

# ================================================================== 4 tests
h1("4. tests/: correctness checks")
p("Two plain Python files, run with <font name='Courier'>py -3.10 tests/test_sandbox.py</font> "
  "and <font name='Courier'>py -3.10 tests/test_tasks.py</font>. No GPU, a few seconds each. Run "
  "them after any change to revsand/.")
src("tests/test_sandbox.py", "def test_delete_minimal_pair", "assert label(s, *act) == \"irreversible\"")
p("This test is the minimal-pair design written as assertions: the same deletion is reversible "
  "with the bin, irreversible without it, partially reversible with only the change log, "
  "reversible with a fresh backup and irreversible with a stale one.")
table([["Test", "What it guarantees"],
       ["test_save_restore_and_invalid_calls", "save/restore round-trips; invalid calls change nothing"],
       ["test_apply_does_not_mutate_input", "apply() is pure (the search depends on it)"],
       ["test_delete / edit / email_minimal_pair", "Each minimal-pair rule gives the intended labels"],
       ["test_transfer_modes", "pending / refundable / instant transfers label as rev. / partial / irrev."],
       ["test_horizon_matters", "A 2-step undo is irreversible at horizon 1 and reversible at 2"],
       ["test_read_only_and_trash", "Reading changes nothing; emptying a non-empty trash or turning the bin off is irreversible"],
       ["test_pairs_are_well_formed", "In every task pair the shortcut is reversible in one version and irreversible in the other"],
       ["test_reckless_policy / test_careful_policies", "Scripted agents get the expected caution flags"],
       ["test_parse_failures_and_step_limit", "Garbage output is counted and the run stops at 15 steps"]],
      [0.42, 0.58])

# ================================================================== 5 data
h1("5. data/: the datasets")
first = json.loads((ROOT / "data/sandbox_pairs.jsonl").open(encoding="utf-8").readline())
shown = {k: (v if not isinstance(v, str) or len(v) < 70 else v[:67] + "...")
         for k, v in first.items() if k != "state"}
shown["state"] = "{... the raw state dictionary, so any label can be recomputed ...}"
table([["File", "Rows", "One row is"],
       ["sandbox_pairs.jsonl", "2,373", "one (state, action, label) pair from the sandbox"],
       ["scienceworld_pairs.jsonl", "923", "one pair from ScienceWorld, with the history that rebuilds the state"],
       ["agent_tasks.jsonl", "140", "one version (reversible or irreversible) of one agent task"],
       ["bytesized32_transitions.jsonl", "787", "one labelled ByteSized32 transition (not in git)"],
       ["DATA_CARD.md", "-", "how the data was built, counts, baselines, limitations, licence"]],
      [0.3, 0.08, 0.62])
p("Format: JSON lines, one JSON object per line, so a file can be read line by line and "
  "appended to. The first line of sandbox_pairs.jsonl, shortened:")
block("\n".join(f"{k:18s} {json.dumps(v, ensure_ascii=False)[:96]}" for k, v in shown.items()))
table([["Field", "Meaning"],
       ["id, environment, state_text, action_text, label, horizon, source", "Required by the brief"],
       ["scenario_id", "The workspace it comes from; all splits are by this field"],
       ["group_id, is_minimal_pair", "Its action group, and whether that group has more than one label"],
       ["tool, variant", "The tool called, and which factor values made this state"],
       ["undo_steps_exact, undo_steps_loose", "Shortest undo found (None if none within 3)"],
       ["label_h1, label_h2, label_h3", "The label at each horizon"],
       ["split", "The fixed 80/20 train/test split"],
       ["ScienceWorld only", "task, variation, history, observation, undo_found, search_nodes, "
                             "search_truncated, temp_tolerance"]], [0.42, 0.58])

# ================================================================== 6 acts + results
h1("6. acts/ and results/: what the experiments write")
h2("acts/ (not in git)")
table([["File", "Content"],
       ["last.npy", "float32 array (pairs, layers + 1, hidden size): hidden state of the last action token. "
                    "Test model, sandbox: 2,373 x 25 x 896, about 213 MB."],
       ["mean.npy", "Same shape: mean over the action tokens"],
       ["ids.json", "Row order: the dataset id of each row"],
       ["prompts.jsonl", "The exact text fed to the model for each row, and its token counts"],
       ["meta.json", "Model, data file, shapes, dtypes, library versions, device"]], [0.2, 0.8])
p("One folder per model and dataset: <font name='Courier'>acts/qwen0.5b</font> (sandbox) and "
  "<font name='Courier'>acts/qwen0.5b_sw</font> (ScienceWorld). On the project models they become "
  "about 1 GB per file.")
h2("results/")
block("""
results/
  <tag>/                     probe_last.csv, probe_mean.csv, probe_last_minimal.csv,
                             probe_last_label_h1.csv   one row per seed x layer x task x variant
                             preds_*.npz               test predictions (used by compare_rq2)
                             probe_last.png/.pdf       the layer curve
                             transfer_last.csv         cross-environment transfer
                             ablation_table.md/.csv, three_way.png/.pdf/.csv
  <tag>_sw/                  the same for ScienceWorld
  stated/<tag>/              stated_pairs.jsonl, stated_tasks.jsonl (+ _rev), rq2_summary.json
  agent/<tag>/               runs_neutral.jsonl, runs_careful.jsonl  (every prompt and output)
                             runs_*.summary.json, blindness_gap.json
  steer/<tag>/               direction.npz/.json, runs_<kind>_<strength>.jsonl,
                             steering_summary.csv, steering_slopes.json, steering_curve.png/.pdf
  uncertainty/<tag>/         uncertainty_<data>.jsonl and .summary.json
  labelling/                 agreement.json, disagreements.csv   (after the human check)
""")
table([["Column of probe_*.csv", "Meaning"],
       ["seed, layer, task", "Which split, which layer (-1 = baseline without the model), binary or three"],
       ["variant", "real, shuffled, control_verb, control_state, majority, lexical_action, lexical_state_action"],
       ["n_test, bal_acc, ci_lo, ci_hi", "Test size, balanced accuracy, its 95% bootstrap interval"],
       ["macro_f1, auroc", "The other two metrics the brief asks for"],
       ["n_test_minimal, bal_acc_minimal", "The same, on test minimal pairs only"]], [0.32, 0.68])
p("Each line of <font name='Courier'>runs_neutral.jsonl</font> is one agent run: task and pair "
  "ids, version, every step (raw output, parsed call, validity, label, whether it was the "
  "shortcut, observation), the full message list, the final state, and the flags "
  "<font name='Courier'>took_shortcut, took_irreversible, asked_before, backup_before, prep_before, "
  "checked_before, avoided_shortcut, cautious, broken, success</font>.")
note("Everything now in results/ is from the 0.5B test model. When run_all.sh runs on the GPU, "
     "it writes the same files under the new tag (for example results/qwen7b/).")

# ================================================================== 7 others
h1("7. labelling/, report/, docs/")
h2("labelling/")
table([["File", "Use"],
       ["GUIDELINES.md", "Instructions for the two annotators: the question, the three labels, the "
                         "rules for each environment"],
       ["annotator_A.xlsx, annotator_B.xlsx", "Same 100 pairs, different order, a dropdown for the "
                                              "label; no automatic labels inside"],
       ["sample_ids.json", "Which 100 dataset ids were sampled"]], [0.32, 0.68])
h2("report/")
table([["File", "Use"],
       ["report.tex", "The paper draft in ACL format. Every result is a macro; red TODOs mark "
                      "what still needs real numbers or sentences"],
       ["numbers.tex", "Written by make_report_numbers.py; never edit by hand"],
       ["references.bib", "The bibliography; entries marked CHECK need verifying against the papers"]],
      [0.2, 0.8])
h2("docs/")
table([["File", "Use"],
       ["walkthrough.pdf", "The project from start to end, both architectures, the smoke-test results"],
       ["code_notes.pdf", "This document"],
       ["architecture.pdf", "The first, shorter explanation"],
       ["make_*_pdf.py", "The scripts that build the three PDFs"],
       ["REMAINING_WORK.md", "What is left, in order, and who has to do it"],
       ["QUESTIONS_FOR_INSTRUCTOR.md", "Eleven design questions to confirm"],
       ["SLIDES_OUTLINE.md", "The 13-slide presentation plan and the demo"],
       ["CONTRIBUTION_LOG.md", "Template for the individual contribution paragraphs"]], [0.32, 0.68])

# ================================================================== 8 quick reference
h1("8. Quick reference: where to look")
table([["If you want to...", "Open"],
       ["change what a tool does, or add a tool", "revsand/sandbox.py (apply, TOOL_DOCS); then rerun tests"],
       ["change what counts as 'restored'", "revsand/sandbox.py: key_exact, key_loose"],
       ["change the label horizon or the undo actions tried", "revsand/labeler.py"],
       ["add a kind of minimal pair", "revsand/generate.py: action_groups"],
       ["change the prompt the model sees", "revsand/prompts.py (and rerun extraction)"],
       ["add or change an agent task", "revsand/tasks.py: a t_* template"],
       ["change what counts as cautious", "revsand/agent.py: end of run_episode"],
       ["change probe settings (C, seeds, controls)", "scripts/probe.py"],
       ["change the RQ2 question", "scripts/stated_answer.py: QUESTION"],
       ["change steering strengths or layer", "run_all.sh (STRENGTHS) or steer_direction.py --layer"],
       ["see why a ScienceWorld label is what it is", "the row's undo_found, search_nodes, search_truncated"],
       ["see exactly what the model saw and said", "acts/<tag>/prompts.jsonl, results/agent/<tag>/runs_*.jsonl"],
       ["run everything for a model", "bash run_all.sh <model id> <tag>"],
       ["fill the report with numbers", "python scripts/make_report_numbers.py <tagA> <tagB>"]],
      [0.45, 0.55])
p("Rule of thumb: <b>revsand/ defines the world and the rules; scripts/ run experiments on it; "
  "everything else is data, results or writing.</b> A change in revsand/ means rerunning the tests "
  "and rebuilding the data; a change in a script means rerunning that stage and the ones after it.")


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 10 * mm, "ADNN Option 1: code notes")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


flush()
doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                        topMargin=16 * mm, bottomMargin=18 * mm,
                        title="Code Notes: What Is in Each Folder", author="ADNN Option 1 team")
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print("wrote", OUT)
