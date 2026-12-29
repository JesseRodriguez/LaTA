# Setting LaTA up with a professor: a guide for agents

Take the professor from a fresh clone to their first graded assignment. Read
[AGENTS.md](../../AGENTS.md) first; its rules hold throughout.

## How to work

- **One step at a time.** Say what happens next and why in a sentence or two, do it, say how
  it went. Do what you can yourself; hand over only what needs their password, login,
  judgment or permission.
- **Ask few questions at once**, in plain words, each with a suggested answer.
- **Keep `SETUP_PROGRESS.md`** (git-ignored) up to date: phases done, choices made and why,
  what is waiting for whom. No student data, no passwords. If it exists when you start, read
  it, run the doctor, say where things stand, and go on from there.
- **Verify every step** with the check given. If something fails twice, stop, say plainly what
  is wrong, and offer the choices.
- **Give time and size before anything long.** Run downloads in the background and carry on
  with the rubric meanwhile.
- **Commands for them to run** go one at a time, whole, with the folder:
  `cd /full/path/to/LaTA && uv run ...`. The first time, explain how to open a terminal (Mac:
  Cmd-Space, "Terminal", Enter), paste, and press Enter; that nothing shows while a password is
  typed; and that they should tell you what it said, leaving out names.
- They can stop after any phase. Say what works already and what is next.

## Phase 0: Welcome

Tell them, in your own words:

- what LaTA does: compares each LaTeX submission with their solution and a rubric, on this
  computer, and writes each student a PDF with points and hints; with Gradescope connected it
  can also fetch submissions and enter grades;
- what it needs: students submit **LaTeX source** (`.tex`), and this computer has a strong
  enough GPU or an Apple Silicon chip with plenty of memory;
- that you, the agent, run on a company's servers, so you will not look at student work, and
  they should not paste any into this conversation;
- that they stay responsible for the grades, and that you will have them check the first ones;
- the plan: about an hour of their attention, plus a model download that can take hours.

Then ask, in one message:

1. Which course and subject, about how many students, how many problems per assignment?
2. Do students already submit LaTeX source? Through Gradescope? The compiled PDF too, and is
   that a separate Gradescope assignment? Is the course linked to Canvas?
3. Is this the computer that will do the grading, and can it stay on overnight? Is there
   already a model on it (a large `.gguf` file, or one in Ollama), and where?
4. Do assignments include plots or sketches? Who grades those now, and would they like LaTA to?
5. Is a real assignment with a LaTeX solution at hand, to start with?

If students do not submit LaTeX, say now that LaTA cannot grade their work, and stop there
unless they want to change that. If this is not the grading computer, continue on that one.

## Phase 1: Look at the computer

```bash
uv run python -m lata.doctor
```

If `uv` is missing, ask, then install it (`curl -LsSf https://astral.sh/uv/install.sh | sh`;
other ways: [docs.astral.sh/uv](https://docs.astral.sh/uv/getting-started/installation/)).
uv fetches the right Python by itself.

Explain the result in two or three sentences: what they have, what is missing, which models
fit. ❌ must be fixed, ⬜ is a later step. Settle the model (phase 3) before installing
anything, so that they do not install for nothing on a computer that cannot do it.

## Phase 2: Install what is missing

Ask once for the whole list, with sizes, then install and run the doctor again.

| | macOS | Linux | Windows |
|---|---|---|---|
| Package manager | [Homebrew](https://brew.sh) (they run its installer) | the system's | WSL2 with Ubuntu, then as Linux |
| LaTeX (~6 GB) | `brew install --cask mactex-no-gui` (**they** run it: it asks for a password) | `sudo apt-get install texlive-latex-extra texlive-fonts-recommended` (**they** run it) | |
| llama.cpp | `brew install llama.cpp` | `conda install -c conda-forge llama.cpp` (CUDA builds) or `brew install llama.cpp` | |
| Ollama, only for an Ollama model | [ollama.com/download](https://ollama.com/download) | same | |
| Gradescope connection (~550 MB), can wait until phase 8 | `uv sync --extra gradescope`, then `uv run playwright install chromium` | same | |

- After installing LaTeX, a new terminal may be needed before `pdflatex` is found.
- On Linux with an NVIDIA card, make sure llama.cpp really uses it: `llama-server --list-devices`
  must show the card. A CPU-only build works but is far too slow.
- Plain `uv sync` removes the Gradescope extra again; always add `--extra gradescope` once it
  is in use.
- Do not build llama.cpp from source unless the packaged one cannot load the model.

## Phase 3: Choose and download the model

If a model is there already, set `system.grader.model` (and `system.model_dirs`, if it is not in
`~/models`) in the config and run the doctor again; with a ✅, go on to phase 4.

Otherwise, the doctor lists the models that fit, best first, with the download command and what is known
about each. **Recommend the first**, unless:

- they want plots graded: then one that can grade plots;
- the disk is too full, or the computer must do other heavy work at the same time: a smaller one.

Tell them what the evidence is, in its own terms. "Agreement" is how often the model gave the
same points per rubric item as a much larger commercial model on the author's past homework.
A model "not measured" may be fine or not; the demo and their own check will show. Do not
offer models outside the list as if they were equivalent. Newer ones appear all the time and
may well be better, but nobody has checked them with LaTA; if the professor wants to try one,
the demo is the first test, not the last.

Say the size and that it can take hours, get a yes, run the command **in the background**, and
go on with phase 4 meanwhile. (An interrupted download continues when the command is repeated.)
On a Mac, `caffeinate -i` before the command keeps the computer awake.

### If no model fits

Below about 24 GB of GPU memory there is no model we would grade students with. Options, in
this order:

1. **Another computer**: a lab workstation, a colleague's Mac Studio, a department server.
   LaTA runs there; everything here applies.
2. **A model server run by the university** (many have one). LaTA can use any
   OpenAI-compatible address ([how](../GETTING_STARTED.md#using-an-openai-compatible-server-llamacpp-vllm)).
   Student work then leaves this computer, so the university must have approved that server
   for student records. The professor asks; do not assume.
3. **A computer to buy**: an Apple Silicon Mac with at least 48 GB for the smaller model, or
   192 GB or more for the reference setup.

Do not point LaTA at a commercial API as a way out. It would send student work to a company,
which most universities do not allow without an agreement.

## Phase 4: The config

```bash
cp config.example.yaml config.yaml
```

Fill in what you know, keeping the comments, and explain each choice briefly:

| Setting | From |
|---|---|
| `system.grader.model`, `grading.concurrency` | the doctor's suggestion |
| `system.model_dirs` | only if the model is not in `~/models` |
| `grading.subject` | the course |
| `grading.figures.mode` | `shadow` if they want plots (figures are graded for them to look at, not in grades), else `off` |
| `grading.late_penalties` | **their syllabus**: per-day rate, or `enabled: false` |
| `email` | phase 7 |

`paths`, `assignment_name` and `due_date` are for grading one export at a time; with the
watcher they are set per assignment.

## Phase 5: The demo

When the model is there and the doctor shows no ❌:

```bash
uv run python -m lata.demo
```

It grades three made-up students and compares the result with what a careful grader would
take off. It takes from a few minutes to half an hour, depending on the computer. You may
read everything in `demo_run/`: nobody in it is real.

- **✅**: have the professor open the three reports in
  `demo_run/data/output/DEMO_Feedback/`. This is what students will get. Ask what they think
  of the hints and the tone.
- **Differences**: go through each with them. One or two judgment calls are normal.
- **❌ Too many differences**: do not go on with this model. Try the next one up, or see "If no
  model fits".
- **It did not run**: `demo_run/data/output/DEMO_Feedback/llama_server.log` says why. Not
  enough memory: lower `grading.concurrency`, close other programs, or take the smaller model.
  Unknown architecture: update llama.cpp.

The demo's problems are short, so real ones take longer: the reference setup grades the demo
at about 110 problems an hour and real homework at about 40. Scale the demo's speed by that,
and by students times problems. If a class would take longer than a night or two, say so now.

## Phase 6: The first real assignment

Use one that is over and has been graded by hand, if there is one: then there is something to
compare with, and nothing is at stake.

1. **Solution** in `data/solutions/<NAME>.tex`, each problem starting with `\Prob{1}` or
   `\section*{Problem 1}`. If theirs is different, offer to add the markers to a copy. Reference figures for plots go in
   a folder named after the solution, `data/solutions/<NAME>/`.
2. **Students' template.** Their files should have the same markers, or LaTA has to guess
   where problems start. `examples/student_template.tex` can be handed out as it is.
   Existing submissions without markers: ask how the template looks, and test on a few.
3. **Rubric**: follow [RUBRICS.md](RUBRICS.md), including its review of every figure item.
4. **Submissions**: the professor downloads the export from Gradescope (assignment, *Review
   Grades*, *Export Submissions*) and moves the `.zip` to `data/input/inbox/`, without
   unpacking it, for the `.tex` **and** for the PDF assignment. If students submit no PDF, set
   `grading.pdf_assignment: false`. Not on Gradescope:
   see the folder layout in [Getting Started](../GETTING_STARTED.md#step-1-download-gradescope-submissions).
5. **Config**: set `paths` and `assignment_name` (such as `HW1`); `due_date` in GMT: ask for
   the local time and convert it, minding daylight saving time, and end it in `:59` (a second
   late costs a day); and `points_awarded_elsewhere`: every point LaTA does not count, which
   includes plots in shadow mode. Late penalties are charged on the total. The doctor shows
   how the rubric's points divide.
6. **Two or three students first.** The professor runs this (it prints names), choosing one
   strong, one weak and one in between:
   ```bash
   uv run grade.py --student "Their Name"
   ```
7. **They read those reports closely** against their own judgment. For each disagreement ask
   what was wrong, without the name, and decide together: is it the rubric's wording (usually),
   the solution, or the model? Change the wording, regrade with
   `uv run grade.py --regrade "Their Name"`, and look again.
8. When they are satisfied, `uv run grade.py` grades everyone. They then check a sample, more
   at first, and every report LaTA held or flagged.

**If a run fails**, its logs are in `data/output/`, where you may not look. Have them read you
the last lines without names. Run the demo again: if it fails too, the cause is the setup, and
you can read everything in `demo_run/`; if not, it is something in that assignment's files.

Do not go on until the professor says they trust the result. If they do not, stopping here is
a good outcome.

## Phase 7: Email

Skip this if feedback will be handed out another way.

- **Mac**: `email.backend: applescript` sends through the Mail app, with no password. Their
  university account must be set up in Mail; put its address in
  `email.applescript.from_account`.
- **Otherwise SMTP**: `backend: smtp` with the university's outgoing server, port and
  encryption (its IT help pages list them). The password is asked for each time and never
  stored. Universities on Microsoft 365 or Google often block this or need an app password;
  IT can say. If it is blocked and there is no Mac, LaTA cannot send email from there.

Set `email.student_domain` (such as `university.edu`) to be warned about other addresses,
and look over the email's wording with them. Then **they** run, with their own address:

```bash
uv run python -m lata.email_check --to THEM@university.edu
```

## Phase 8: Gradescope and the watcher

Only if they use Gradescope, and after an assignment has gone well by hand. The watcher does a
whole term: fetches submissions, grades after the deadline, enters grades, and sends feedback
when told to.

1. If the doctor says the Gradescope connection is missing, install it now (phase 2). Then walk
   them through [Setting up Gradescope assignments](../USER_GUIDE.md#3-setting-up-gradescope-assignments):
   a `.tex` and a PDF assignment per homework, with matching titles, and one question for
   LaTA's grade. They make the changes on Gradescope.
2. They sign in; a browser window opens and closes by itself:
   ```bash
   uv run python -m lata.gradescope login
   ```
3. They add assignments. It asks for the course id (the number in the course's address on
   Gradescope) and then suggests an answer to every question, mostly right as it stands; stay
   with them and explain:
   ```bash
   uv run python -m lata.setup_watch --config config.watch.yaml
   ```
   Then check `config.watch.yaml` with them, above all the due dates and
   `points_awarded_elsewhere`. `watch.notify_email` starts as `null`:
   fill in their address, or LaTA's calls for attention stay on this computer.
   `auto_send_feedback` stays `false`.
4. They run it with `--dry-run`, which changes nothing, and tell you if the counts are right:
   ```bash
   uv run grade.py --config config.watch.yaml --dry-run
   ```
5. Before the first real run, say exactly what it does without asking again: it **enters
   grades on Gradescope** (unpublished until they publish) and **emails students whose
   submission is incomplete** (`watch.send_notices: false` turns that off). Feedback waits for
   `send`. Then they start it (without `caffeinate -i` on Linux):
   ```bash
   caffeinate -i uv run grade.py --config config.watch.yaml
   ```
6. Go over [Releasing feedback](../USER_GUIDE.md#6-releasing-feedback) and
   [When LaTA needs you](../USER_GUIDE.md#9-when-lata-needs-you) together.

## Phase 9: Wrap up

Finish `SETUP_PROGRESS.md` with what is set up, and tell them:

- what they do each week: a rubric and solution per assignment, `setup_watch`, check a sample,
  `send`;
- to come back to an agent for each new rubric ("make a rubric for HW3");
- to tell students that a language model grades their work and how to ask for a regrade, as
  their university requires;
- for plots: compare `figures_review.html` with their own grading for a few assignments before
  setting `figures.mode: grade`;
- `git pull`, then `uv sync --extra gradescope`, brings updates; read `RELEASE_NOTES.md` first,
  and not in the middle of an assignment.
