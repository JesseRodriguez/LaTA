# LaTA: Large Language Teaching Assistant

LaTA grades LaTeX-based STEM homework with a local open-source LLM. It reads student
submissions from Gradescope, grades each problem against your reference solution and
rubric, and produces an individual PDF feedback report per student. Left running, it
fetches submissions from Gradescope as they arrive, grades them once they are due,
enters the grades on Gradescope, and emails the feedback when you release it.

> [!TIP]
> **New here? Let an agent set LaTA up with you.** Clone the repository, open Claude Code (or
> another coding agent) in it, and say *"help me set up LaTA"*. It checks your computer,
> installs what is missing, picks a grading model that fits, and stays with you until your
> first assignment is graded. [Getting started](#getting-started)

> [!NOTE]
> **Reference setup — what LaTA is developed and run on in production (v2.0.0, Fall 2026)**
>
> | | |
> |---|---|
> | **Hardware** | Apple Mac Studio, M3 Ultra, **256 GB** unified memory (macOS 26) |
> | **Grading model** | **Qwen3.8-Flash-Next**, Unsloth GGUF **UD-Q4_K_XL** ([`unsloth/Qwen3.8-Flash-Next-GGUF`](https://huggingface.co/unsloth/Qwen3.8-Flash-Next-GGUF), ~112 GB, plus `mmproj-F16`), served by llama.cpp's `llama-server`, which LaTA starts itself (`grader.model: "Qwen"`) |
> | **Model settings** | 4 slots (`grading.concurrency: 4`), 32k context per slot, `reasoning_effort: low`, temperature 0.1, top_p 0.9, presence_penalty 0.2, max_tokens 16384, **no** repeat penalty, **no** reasoning budget, flash attention auto — all applied automatically for this model |
> | **Segmentation model** | `gpt-oss:20b` via Ollama (optional; only used when a submission's problems cannot be found by pattern) |
> | **Typical throughput** | **about 40 problems per hour** with 4 slots — roughly 13 students an hour on a three-problem assignment |
>
> This is the configuration that has graded full classes end to end. Smaller machines need
> smaller models ([what is known about them](docs/GETTING_STARTED.md#grader-rubric-evaluation));
> LaTA has only been tested on Apple Silicon.

```
LaTA Grading System - Automated grading workflow using open-source LLMs.
Copyright (C) 2026 Jesse A. Rodriguez

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License
along with this program. If not, see <https://www.gnu.org/licenses/>.
```

**New in v2.3.0:** setup and rubric writing with an agent, a doctor, a demo and a rubric
checker. See the [release notes](RELEASE_NOTES.md) and the [User Guide](docs/USER_GUIDE.md).

---

## Getting started

### With an agent (strongly recommended)

You need a computer with a strong GPU or an Apple Silicon Mac with plenty of memory (48 GB
at the very least), students who submit LaTeX, and an agent that can run commands:
[Claude Code](https://code.claude.com/docs) or any other that reads `AGENTS.md`.

```bash
git clone https://github.com/JesseRodriguez/LaTA.git
cd LaTA
claude
```

Then say:

> Help me set up LaTA.

It goes at your pace, asks before it installs or downloads anything, and picks up where you
left off if you come back another day. In order: it looks at what your computer can run;
installs LaTeX and a model server; downloads a grading model; grades a made-up homework to
show that everything works; writes a rubric for your first assignment and goes through it with
you; has you check the first graded reports; and, if you want, connects Gradescope and email.

Later, for each assignment: *"Make a rubric for HW3 from this assignment and solution."*

**Student work stays private.** Grading happens on your computer. The agent itself runs on its
provider's servers, so it is instructed never to open student files (and Claude Code's
file tools are blocked in those folders). Do not paste student work into the conversation, and sign
in to Gradescope and email yourself when it asks you to. The instructions it follows are in
[AGENTS.md](AGENTS.md) and [docs/agents/](docs/agents/), if you want to read them first.

### By hand

[Getting Started](docs/GETTING_STARTED.md) has the details; in short:

```bash
uv sync --extra gradescope                 # or just `uv sync` without the Gradescope connection
uv run playwright install chromium         # only for the Gradescope connection
uv run python -m lata.doctor               # what is missing, and which grading models fit
cp config.example.yaml config.yaml         # then set the grading model, email, late penalties
uv run python -m lata.demo                 # grade a made-up homework and check the result
```

---

## How It Works

Each submission goes through four stages:

1. **Ingest** -- Reads the Gradescope export: student metadata, the LaTeX source, and the submission times of both the `.tex` and the PDF assignment (late penalties use the later of the two).
2. **Segment** -- Splits each student's `.tex` file into problems, by pattern (`\Prob{N}`, `\section{...}`) or, failing that, with a small LLM.
3. **Grade** -- A reasoning LLM grades each problem against the reference solution and rubric, returning structured JSON: a score per rubric item, an internal audit note for the instructor, and a Socratic hint for the student. Scores are checked against the rubric before they are used.
4. **Report** -- Results are rendered into a LaTeX feedback report and compiled to PDF, with late penalties and extra credit applied.

Around that pipeline, LaTA can run in two ways:

- **Watching** (new) -- List a term's assignments and leave `grade.py` running. It fetches submissions from Gradescope, grades each student once the deadline has passed and both files are in, enters the grades on Gradescope, emails students whose submission is incomplete, and sends feedback when you release it. Late submissions and corrections are handled the same way, until you stop it.
- **One assignment at a time** -- Export from Gradescope, drop the `.zip` files in a folder, run `grade.py`, then send feedback with `post_grading.py`.

---

## Key Features

- **Unattended watching** -- Grades submissions as they arrive, after the deadline, until you stop it; tracks every student across the `.tex` assignment, the PDF assignment and corrections, so late first passes and incomplete submissions are not missed.
- **Gradescope integration** -- Fetches submissions (only when something changed), enters each grade in the point-adjustment field the way you would, checks the grades are published and complete, and posts them to Canvas when you release feedback. Uses a saved login (SSO works); no password is stored.
- **You choose how feedback is released** -- By default it waits until you have graded any hand-graded questions and published; then one `send` command posts to Canvas and emails everyone ready. Or let LaTA release each student itself, Canvas sync included, as soon as they are fully graded on a published assignment.
- **Missing-file notices** -- Students who submit only the `.tex` or only the PDF are emailed (once) that their submission is incomplete and late penalties are accruing; corrections without a resubmitted PDF are told the corrections grade will not be applied.
- **Parallel grading with a live dashboard** -- Several problems at once against a multi-slot model server, with per-slot progress, throughput, ETA and live reasoning. Stopped runs resume without regrading finished problems.
- **Name a model, and it is served** -- `grader.model: "Qwen"` finds the GGUF file or Ollama model, starts `llama-server` with settings for that model's architecture, and stops it afterwards.
- **Grades plots and sketches** -- Finds the figures in each student's PDF and grades them against reference figures with a vision model, in a shadow mode for comparison with your own grading or as part of the report ([details](docs/FIGURES.md)).
- **Set up and fed by an agent** -- Guides for coding agents to install LaTA on your hardware and to write rubrics from your assignments and solutions, with a doctor, an end-to-end demo and a rubric checker behind them.
- **Fully local inference** -- All LLM calls go to a model server on your machine. No student work leaves it.
- **Any OpenAI-compatible server** -- llama.cpp, vLLM or LM Studio, as well as Ollama.
- **Chunk-based grading with dual feedback** -- Each problem graded independently; internal audit notes for the instructor, Socratic hints for the student.
- **Safety checks** -- Score validation against the rubric, prompt-injection defenses and flags, reports held for review when grading failed or looks suspicious.
- **Late penalties, extensions and corrections** -- Per-day penalties from Gradescope timestamps (including hand-graded points), per-student extensions, and a corrections workflow that preserves original extra credit and late penalties.
- **Post-grading tools** -- Feedback auditing, TA workload splitting, and email (SMTP or macOS Mail.app).
- **Gradescope autograder** -- A companion validator that checks students' `.tex` submissions on Gradescope before they reach LaTA.

---

## Testing and Performance

LaTA has been used in production at Oregon State University: for ME 373 (Numerical Methods) in Winter 2026 -- 8 assignments, about 180 students each, graded with `gpt-oss:120b` -- and for ME 461/561 (Gas Dynamics) in Fall 2026 with the watcher and Gradescope integration, graded with Qwen3.8-Flash-Next (see the reference setup above).

| Model | Slots | Throughput (M3 Ultra) |
|---|---|---|
| Qwen3.8-Flash-Next UD-Q4_K_XL (llama.cpp) | 4 | about 40 problems/hour |
| `gpt-oss:120b` (Ollama) | 1 | about 1 problem/minute |
| `gpt-oss:120b` (Ollama) | 4 | about 1.5x the single-slot rate |

How the models compare in quality, and what is known about smaller ones, is in [Getting Started](docs/GETTING_STARTED.md#grader-rubric-evaluation). Grading of plots was compared with TA grading separately ([results and limits](docs/FIGURES.md#how-well-it-works)). A test suite with made-up students covers the watcher's rules, the Gradescope workflow (against a fake Gradescope) and the grading pipeline: `uv run python tests/run_all.py`.

---

## Everyday use

### Watching a term's assignments

```bash
uv run python -m lata.gradescope login               # once: sign in to Gradescope in a browser window
uv run python -m lata.setup_watch --config config.watch.yaml   # pick assignments; IDs and due dates are filled in
uv run grade.py --config config.watch.yaml --dry-run # see what would happen, change nothing
caffeinate -i uv run grade.py --config config.watch.yaml        # leave it running
# ...when it says feedback is ready: grade hand-graded questions, publish, then type `send`
```

A new `config.watch.yaml` starts as a copy of your `config.yaml`, so model, email and
late-penalty settings carry over. The [User Guide](docs/USER_GUIDE.md) walks through it all.

### One assignment at a time

```bash
# 1. Download the Gradescope exports (.tex and PDF assignments) into data/input/inbox/
# 2. Put the rubric in data/rubrics/ and the solution in data/solutions/
#    (an agent can write the rubric; the format is in data/rubrics/example_rubric.yaml)
# 3. Set paths, assignment name and due date in config.yaml
uv run grade.py                              # grade (live dashboard with grading.concurrency > 1)
uv run grade.py --student "Jane Doe"         # or test on one student first
uv run python post_grading.py audit          # check for grading issues
uv run python post_grading.py send-feedback  # email feedback
```

Output appears in `data/output/{assignment_name}_Feedback/` with individual PDFs, LaTeX source logs, and debug files.

---

## Documentation

| Guide | Description |
|-------|-------------|
| [Setup guide for agents](docs/agents/SETUP.md) | What an agent follows to set LaTA up with you |
| [Writing a rubric](docs/agents/RUBRICS.md) | How to turn an assignment and solution into a rubric; for agents, and for people |
| [User Guide](docs/USER_GUIDE.md) | The watched workflow end to end: setup, each assignment, release, corrections, troubleshooting |
| [Release Notes](RELEASE_NOTES.md) | What is new in each version, and how to upgrade |
| [Getting Started](docs/GETTING_STARTED.md) | Setup by hand, configuration reference, rubric writing guide, and troubleshooting |
| [Watching Assignments](docs/WATCHING.md) | Leave LaTA running: it grades submissions as they arrive, sends notices and feedback, and handles corrections |
| [Grading Plots and Sketches](docs/FIGURES.md) | Figure sections in a rubric, shadow and grade modes, looking over the results, how well it works |
| [Corrections Workflow](docs/CORRECTIONS_WORKFLOW.md) | How to re-grade student corrections while preserving original extra credit |
| [Post-Grading Tools](docs/POST_GRADING.md) | Audit, TA splits, email distribution, and late penalty adjustments |
| [Email Quick Start](docs/email/EMAIL_QUICK_START.md) | Setting up email delivery of feedback PDFs |
| [Email Safety Guide](docs/email/EMAIL_SAFETY_GUIDE.md) | Pre-send verification and safety procedures |
| [AppleScript Email](docs/email/APPLESCRIPT_EMAIL_GUIDE.md) | macOS Mail.app integration via AppleScript |
| [Gradescope Autograder](gradescope_autograder/README.md) | Companion submission validator for Gradescope |

---

## Project Structure

```
LaTA/
├── grade.py                    # Main entry point for grading
├── post_grading.py             # Post-grading tools (audit, TA splits, email)
├── config.example.yaml         # Configuration template
├── RELEASE_NOTES.md            # What changed in each version
├── AGENTS.md                   # Instructions for coding agents (also CLAUDE.md, .claude/skills/)
├── src/lata/                   # Core library
│   ├── ingest.py               #   Gradescope export parsing
│   ├── inbox.py                #   Unpacks Gradescope .zip exports
│   ├── pipeline.py             #   Grades one assignment (what grade.py runs)
│   ├── watch.py                #   Watches a list of assignments until stopped
│   ├── ledger.py               #   Per-student state and the watcher's rules
│   ├── gradescope.py           #   Gradescope session (login, exports, grades, Canvas)
│   ├── gradescope_sync.py      #   Fetching from and entering grades on Gradescope
│   ├── setup_watch.py          #   Adds Gradescope assignments to the watch config
│   ├── scheduler.py            #   Parallel grading and the live dashboard
│   ├── serving.py              #   Finds a named model and serves it (llama-server)
│   ├── segmenter.py            #   Problem extraction via LLM
│   ├── grader.py               #   LLM-based rubric evaluation
│   ├── rubric.py               #   What the rubric grades: LaTeX and figure sections
│   ├── figures.py              #   Finds the figures in a student's PDF
│   ├── figure_grader.py        #   Grades them from the images
│   ├── figure_review.py        #   figures_review.html
│   ├── doctor.py, models.py    #   Checks the computer and setup; suggests grading models
│   ├── demo.py                 #   Grades examples/demo and checks the result
│   ├── check_rubric.py         #   Checks a rubric against its solution
│   ├── email_check.py          #   Sends you a test email
│   ├── reporter.py             #   PDF generation and error recovery
│   ├── emailer.py              #   SMTP email backend
│   ├── applescript_mailer.py   #   macOS Mail.app backend
│   └── validate_and_fix_scores.py  # Score consistency checks
├── examples/                   # A made-up homework (used by the demo), a template for students
├── tests/                      # Made-up-student tests: uv run python tests/run_all.py
├── templates/
│   └── feedback_report.tex     # Jinja2 LaTeX template for feedback PDFs
├── gradescope_autograder/      # Companion Gradescope validator
├── data/
│   ├── input/                  # Gradescope exports (git-ignored)
│   ├── output/                 # Generated feedback (git-ignored)
│   ├── rubrics/                # YAML rubric files (git-ignored except example)
│   └── solutions/              # Reference solutions (git-ignored)
└── docs/                       # Detailed documentation (docs/agents/: guides for agents)
```

---

## Security and Privacy

- **All inference is local.** Student work is graded by a model server on your machine (llama.cpp or Ollama on localhost) and is never sent to an LLM service.
- **Gradescope access is yours, and limited.** The Gradescope integration talks only to gradescope.com, as you, through a session you sign in to yourself; LaTA never sees your password. The session is stored in `~/.lata/gradescope-profile/session.json`, readable only by you. LaTA's writes are limited to saving the LaTA question's grade and posting grades to Canvas when you `send`; it never publishes, changes settings or deletes anything.
- **Coding agents are kept away from student work.** An agent that sets LaTA up runs on its provider's servers, so AGENTS.md forbids opening `data/input/` and `data/output/`, and `.claude/settings.json` blocks Claude Code's file tools, and shell commands such as `cat`, there. A script could still read them, so this is a safeguard, not a guarantee: do not ask an agent to look at student files.
- **Student data is git-ignored.** The `data/` directories containing submissions, output, and solutions are excluded from version control by default, as are `config.yaml` and other per-course `config.*.yaml` files.
- **Prompt injection defenses** are layered on the assumption that students have read this code: comments and hidden blocks removed from what the model sees, per-request random delimiters, a scan of the raw submission that sees through common disguises and hidden text, the grading model's own marker, an independent screening request, and reference values withheld from hints. Flagged reports are held for review, and `python -m lata.injection scan` checks past submissions. See the [Getting Started guide](docs/GETTING_STARTED.md#prompt-injection-security).
- **Anonymization** is available via `anonymize: true` in the configuration.

---

## Contributing

Contributions are welcome. Areas of interest:

- Reports from other hardware (Linux with NVIDIA, Windows) and other grading models
- Non-LaTeX submission formats (Markdown, Jupyter notebooks)
- A web interface for reviewing grades

---

## Acknowledgments

- Built on [Ollama](https://ollama.ai) for local LLM inference
- Uses [Jinja2](https://jinja.palletsprojects.com/) for LaTeX templating
- Inspired by the challenge of grading 180+ engineering assignments per week with meaningful, individualized feedback

---

## License

LaTA is licensed under the [GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0-or-later).
