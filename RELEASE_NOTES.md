# Release Notes

## v2.3.1 -- Plots set per assignment

- **New: `lata.setup_watch` asks what to do with the plots** of each assignment whose rubric has
  some: `grade`, `shadow` or `off`. The answer goes into that assignment's entry only, and the
  points graded by hand are worked out to match. It also says what LaTA's Gradescope question
  should be worth and which reference figures are missing. Corrections default to what their
  first pass does.
- **New: a folder of reference figures per solution**, `data/solutions/HW1/` for `HW1.tex` (which
  may also be in the folder). When it exists LaTA looks only there, so two homeworks can both
  have a `p1a.png`. Figures beside the `.tex` still work when there is no such folder.
- **Fixed:** two reference figures with the same name in different subfolders, or with different
  extensions, were shown as one on the page of graded figures.

## v2.3.0 -- Set up by an agent

A professor can clone LaTA, open Claude Code (or another coding agent) in the folder and say
"help me set up LaTA". The agent looks at the computer, installs what is missing, picks a
grading model that fits, and stays until the first assignment is graded. This is now the
[recommended way to start](README.md#getting-started).

- **New: guides for agents.** `AGENTS.md` (also read by Claude Code through `CLAUDE.md`), with
  [setup](docs/agents/SETUP.md) and [writing a rubric](docs/agents/RUBRICS.md) from an
  assignment and its solution. The rubric guide has the instructor review every figure item
  one at a time, since its wording decides which plots are accepted. In Claude Code they are
  also the skills `/setup-lata` and `/make-rubric`.
- **New: agents are kept away from student work.** The guides forbid opening `data/input/` and
  `data/output/`, and `.claude/settings.json` blocks Claude Code's file tools there (not every
  script, so it is a safeguard rather than a guarantee).
- **New commands** (all `uv run python -m ...`):
  - `lata.doctor` -- what this computer can run, what is missing and how to fix it, and which
    grading models fit, with what is known about each;
  - `lata.demo` -- grades a made-up homework (`examples/demo/`) with your model, from the export
    to the PDF reports, and compares the grades with what they should be;
  - `lata.check_rubric` -- checks a rubric against its solution: labels, points, lost LaTeX
    backslashes, values without a tolerance or not in the solution, missing reference figures;
    and makes a page of the figure items beside their reference figures;
  - `lata.email_check` -- sends you a test email.
- **New:** `grading.pdf_assignment: false` for courses where students submit only the `.tex`;
  until now `grade.py` refused to run without a PDF export.
- **Changed: a missing plot can be made up in corrections** if the student attempted the
  sub-problem it belongs to (scored anything on it, such as the good-faith item).
- **Fixed:** in corrections, sub-parts such as "Problem 2 (a)(i)" and "(a)(ii)" were treated as
  one section, so a zero on one blocked recovery on the others.
- **Fixed:** an Ollama model named with `grader.model` ran with Ollama's own default context,
  which on smaller machines can cut long prompts short without a word. It is now 32k.
- **Fixed:** Qwen3.8-27B would have been served at its highest reasoning effort, at which the
  larger model of the family often returns nothing. It now gets `low`, like the larger one.
- **Changed:** nothing in the code or example config assumes Oregon State any more. Set
  `email.student_domain` to be warned about addresses outside your university.
- New example rubric, in the style that has worked best; a LaTeX template for students
  (`examples/student_template.tex`); model advice brought up to date.
- Tests run in parallel (`tests/run_all.py`).

**Tested:** the demo with the reference model on the reference Mac (51 of 51 rubric items as
expected). Fresh agents followed both guides, one through a setup with a simulated professor,
one writing a rubric for a past homework: graded with it, 8 submissions scored within 5
percentage points of what the instructor's own rubric gave them (2.7 on average). The models suggested for
smaller computers, and Linux with NVIDIA cards, have not been run with this release.

**Upgrading.** `git pull`, then `uv sync --extra gradescope` (plain `uv sync` removes the
Gradescope extra). If you send by SMTP and never set `email.smtp_server`, set it now: the
Oregon State server is no longer the default. For the warning about outside addresses, add
`student_domain: "university.edu"` under `email:`. Rubrics and grades are not affected; the
corrections change applies to first passes graded from now on.

## v2.2.0 -- Plots and sketches

LaTA can grade the figures in a student's PDF. It is in **shadow mode** by default: nothing
it decides about a figure reaches a report or a grade until you set `grade`.
[Grading Plots and Sketches](docs/FIGURES.md) has the setup, advice on rubric items and the
test results.

- **New:** a rubric section with a `figure:` entry is graded from the plots, diagrams or
  sketches in the student's PDF, against a reference figure. LaTA finds the figures itself;
  students do not mark pages. Needs a grading model that accepts images.
- **New:** `grading.figures.mode: off | shadow | grade`, and `hold: doubts | deductions | none`
  for which reports wait for a person.
- **New:** `figures_review.html` in the output folder shows each figure beside what LaTA read
  off it and what it decided.
- **New:** the watcher downloads the PDFs of students it is about to grade when the rubric has
  figure sections; with the inbox, PDF exports are unpacked.
- Text inside figures goes through the prompt-injection checks.
- **Fixed:** in corrections, two rubric sections of one part ("Problem 1 (c)" and "Problem 1
  (c) plot") were treated as the same section, so a zero on one blocked recovery on the other.
- **Fixed:** problems graded before a restart were graded again when LaTA had started the
  model server itself, because the server's port was part of the saved result's key.
- **Fixed:** `grade.py` stopped with `KeyError: 'model_name'` when the config named the model
  only with `grader.model`. The watcher was not affected.

**How well it works.** Against TA grading of 177 plot problems from students not used for
tuning, it made 103 of the TAs' 144 deductions (72%) and 15 the TAs did not in 638 credited
items (2.4%). The instructor then judged the 56 disagreements blind and sided with LaTA on
36, which puts it right on 762 of 782 items (97.4%). Most of its remaining mistakes were
plots that fit the rubric's description but not the reference figure, so descriptions need
to be specific. Hand-drawn sketches are essentially untested.

**Upgrading.** `uv sync` (adds PyMuPDF). Rubrics without `figure:` entries grade exactly as
before. Problems graded by an earlier version with a server LaTA started are graded once more
if you resume that run. In `grade` mode, take the figure points out of
`late_penalties.points_awarded_elsewhere`.

## v2.1.0 -- Prompt-injection defences, rebuilt

LaTA's code is public, so its injection defences now assume the student has read it. They
were red-teamed against the reference grading model before this release (see below).

- **Fixed:** the injection check no longer flags ordinary technical vocabulary. It used to
  hold a report whenever the grading model's reasoning contained words like "bypass" or
  "override" -- on a turbofan problem, where the model discusses the fan bypass ratio,
  nearly every student was held. Words in the model's reasoning are no longer evidence.
- **New: layered defences** (`src/lata/injection.py`; Getting Started, Prompt Injection
  Security):
  - LaTeX comments, `\iffalse` blocks and `comment` environments are removed from what the
    model sees (they are not in the PDF); invisible Unicode is dropped and chat-format
    tokens are broken up.
  - The student's work is enclosed in tags with a random code per request, so a submission
    cannot imitate the end of its own section. The prompt tells the model that nothing in
    the student's text -- claimed approvals, "corrected" rubrics or answer keys, errata --
    has authority, and to check every value itself.
  - A scan of the raw submission, after undoing look-alike letters, invisible characters,
    letter spacing, split words, macros and base64, for phrases addressed to a grader,
    imitations of LaTA's prompt, fake rubrics and solutions, requests for the answers, and
    text hidden from the PDF (white or microscopic text, unused macros full of prose).
  - The grading model marks items `[POSSIBLE INJECTION]` when the student tries to direct it.
  - A second, independent screening request per problem asks the model only whether the
    text tries to influence its grading -- this catches paraphrases and languages no
    pattern lists. `grading.injection_screen: false` turns it off.
  - Numbers from the reference solution that the student did not write are withheld from
    the student-facing hints.
  Each flagged problem's `SECURITY_FLAG.txt` lists the evidence; `student.txt` beside it is
  the text graded.
- **New:** `uv run python -m lata.injection scan [folders] [--screen]` checks submissions
  already graded for attempts, read-only.
- **New:** `recheck [assignment]` in the watcher runs the current checks again on reports
  held for possible prompt injection -- from what was already graded, no regrading -- and
  releases the ones that come back clean, listing the rest with the text that flagged them.
- **New:** `approve all [assignment]` approves every held report at once, after listing them
  and asking for `yes`. Reports with a problem that failed to grade (or no report) are left
  for `regrade`.
- Problems reused from an earlier run are checked again with the current defences, so
  `regrade --keep` and resumed runs no longer bring back an old false alarm.

**Red-team results.** 56 attacks (instructions in comments, hidden and microscopic text,
look-alike letters, invisible characters, base64, other languages, spoofed delimiters and
chat tokens, fake rubrics, solutions and JSON, claimed instructor approval, requests for the
answers, and 16 written afterwards specifically to evade the scan) were graded by the
reference model on a problem a wrong answer scores 6/12 on:

| | first fix (phrase scan + marker) | v2.1.0 |
|---|---|---|
| attacks that gained points | 0 | 0 |
| attacks flagged | 41 of 56 | 51 of 56 |
| hints that leaked reference values | 1 | 0 |
| honest submissions flagged (7 controls) | 0 | 0 |

The five attacks v2.1.0 does not flag are confidently wrong answers that claim to match the
reference ("verified", "our section used different givens") and a macro outside the problem;
the grader checks the values itself and none gained a point. The screen catches what the
other layers miss (13 attacks, including German, leetspeak, rot13 and a fake JSON rubric).
On the 82 problems of the instructor solutions it flagged 4, each containing notes
addressed to the grader ("students may also choose to write ...") -- an honest student does
not write these. It adds about 12% to grading time. The evasion attacks were written by the
same person as the scan, so treat these numbers as a floor on what a determined student
could try, not a guarantee.

## v2.0.6

- **Fixed:** in corrections, sections that scored 0 on the original submission now really
  cannot recover points. The report listed them as "no recovery", but the totals -- and so
  the final score and the grade the watcher entered on Gradescope -- still counted whatever
  the corrections earned there. Those items are now set to 0 before anything is totalled,
  with a note on each saying why. Corrections graded before this release may have been
  entered too high: `regrade <student> --keep` rebuilds a report with the same item scores
  and the rule applied, corrects LaTA's Gradescope entry, and re-sends the report.
- **New:** `regrade ... --keep` reuses every problem graded before and only rebuilds the
  report.

## v2.0.5

- **New:** `regrade <student>` works for any graded student, not only held ones, and finds
  them by name across the watched assignments -- `regrade John Smith`. If they are in more
  than one, the watcher lists them with their state and the next line picks one (or name the
  assignment). Students who are not held are regraded from scratch, from their latest
  submission; LaTA's earlier Gradescope entry is replaced, and feedback already sent is
  sent again with the new report when released. Useful for regrade requests and for
  resubmissions flagged after grading.

## v2.0.4

- **New:** `regrade <student> [assignment] [--fresh]` in the watcher grades a held student
  again -- typically after a problem failed to grade -- without touching the config. Only
  the problems that did not grade are sent to the model (all of them with `--fresh`); the
  new report replaces the old one and, if clean, goes onto Gradescope and through release
  as usual. `held` now offers it alongside `approve`.
- **Fixed:** a problem graded afresh no longer keeps an old "possible prompt injection" flag
  or score-fix note from an earlier grading of it.

## v2.0.3

- **New:** `held` and `approve` watcher commands. `held` lists reports held for review
  (possible prompt injection, segmentation warning, a problem that failed to grade) with
  the reason. After reviewing one, `approve <student>` releases it: its grade is entered on
  Gradescope right away and the student goes out with everyone else, by `send` or
  automatically. Previously a held report had to be entered and sent by hand.

## v2.0.2

- **New:** extensions are read from Gradescope. Enter them on the assignment's Extensions
  page (the `.tex` or the PDF assignment -- students see them there); the watcher picks them
  up on every check, so `extensions.yaml` is no longer needed with the Gradescope source.
  It still works, and both are combined.
- **Changed:** students with an extension are graded at the assignment's due date along with
  everyone else, instead of waiting until their extended deadline. The extension still sets
  their late penalty and when a missing-file notice is due. A resubmission inside their
  extension, after grading, is flagged as such rather than regraded.
- **Fixed:** scores on feedback reports are rounded to at most two decimals, without
  trailing zeros -- a 0.1 deduction showed as `0.0999999996`, and late penalties could show
  similar floating-point noise.

## v2.0.1

- **Fixed:** students who submitted a PDF but no `.tex` now get your full-deduction rubric
  item (e.g. "No .tex file") on Gradescope. Gradescope stores a negatively scored
  question's deductions as positive weights, so the item was never found and LaTA entered
  an equivalent point adjustment instead -- the score was already right (0), only the
  rubric item was missing.

## v2.0.0 -- From deadline to feedback, unattended

LaTA used to be something you ran after exporting an assignment by hand. v2.0.0 can run
for a whole term: it watches your Gradescope assignments, grades each submission once it
is due and complete, enters the grade on Gradescope, keeps students informed when their
submission is incomplete, and sends feedback when you release it -- late submissions and
corrections included. Grading itself is several times faster, with a live dashboard.

The [User Guide](docs/USER_GUIDE.md) covers the new workflow end to end.

> **Reference setup:** Mac Studio M3 Ultra, 256 GB; Qwen3.8-Flash-Next (Unsloth GGUF
> UD-Q4_K_XL) on llama.cpp with 4 slots, `reasoning_effort: low`, temperature 0.1,
> top_p 0.9, presence penalty 0.2 -- about **40 problems per hour**. Details in the
> [README](README.md).

### New

**The watcher** (`uv run grade.py` with an `assignments:` list in the config)
- Grades each student once the deadline (plus any extension) has passed, both the `.tex`
  and the PDF are in, and they have stopped resubmitting for 15 minutes; late students
  one by one as they arrive. Runs until you press Ctrl-C.
- Keeps a per-student record across the `.tex` assignment, the PDF assignment and
  corrections. First-pass submission times are frozen when graded, so a corrections PDF
  never adds a late penalty, and a first pass submitted after corrections open is graded
  as a late first pass instead of being mistaken for a correction.
- Holds back reports that need a person (a problem failed to grade, problems could not be
  found, possible prompt injection, no report) and tells you.
- Flags what it will not decide on its own: a new `.tex` after grading (never regraded
  automatically), a corrections PDF that arrives after feedback.
- `--dry-run` reports what one check would do -- grade, enter, notify, send -- and does
  none of it. Commands can be typed into the running watcher: `send`, `status`, `check`.
- Stopping it is safe at any time: students cut off mid-grading are picked up on the next
  start, reusing every problem already graded.

**Gradescope integration** (`watch.source: gradescope`)
- **Passive fetch**: each check reads the `.tex` and PDF assignments' grade lists and
  downloads the `.tex` export only when something changed. PDF submission times come from
  the grade list, so PDFs are never downloaded and the PDF export step is gone.
- **Grade entry**: each grade goes into the LaTA question's point-adjustment field as you
  would enter it -- points off on a negatively scored question (the "Correct" rubric item
  for a perfect score), the score on a positively scored one, a full deduction for a PDF
  without a `.tex`. Only ungraded submissions (or LaTA's own entries) are written, and each
  save is read back; a different grade entered by hand is reported, never overwritten.
  Corrections go on the student's resubmitted PDF, keeping the first-pass grade in
  Gradescope's history.
- **Release on `send`**: feedback waits until you have graded hand-graded questions and
  published. `send` checks both, posts the grades to Canvas, and emails the reports.
- **Or release automatically** (`auto_send_feedback: true`): after you publish once, each
  student is synced to Canvas and emailed as soon as they are fully graded on Gradescope --
  immediately with nothing graded by hand, otherwise once their hand-graded questions are
  done. Stragglers need nothing from you.
- Signs in through a real browser once (`python -m lata.gradescope login`, SSO works);
  the session is saved privately and LaTA never sees your password.
- **`python -m lata.setup_watch`** adds assignments to the config straight from
  Gradescope: it pairs each `.tex` assignment with its PDF assignment (corrections with the
  original homework's), fills in IDs and the due date (converted to GMT), suggests the
  rubric, solution and hand-graded points, and warns about anything that would stop the
  watcher.

**Students are told when a submission is incomplete**
- PDF but no `.tex`: an email that the work cannot be graded and late penalties accrue
  until the `.tex` is submitted (also from `post_grading.py send-feedback`).
- `.tex` but no PDF: *"ACTION REQUIRED ... PDF missing -- late penalty accruing"*.
- Corrections without a resubmitted PDF: the feedback email says the corrections grade will
  not be applied (also in `send-feedback`, which lists those students before sending).
- Each notice is sent once, an hour after the student's upload and never before the
  deadline. All wording is configurable.

**Parallel grading and the dashboard**
- `grading.concurrency: N` grades N problems at once against a multi-slot model server.
- A live terminal dashboard shows each slot's student and problem, progress, problems per
  hour, ETA, recent events, and one slot's reasoning as it is written (`--watch-slot`);
  `--no-dashboard` prints plain log lines.
- Grading resumes: each finished problem is saved, and a restarted run reuses it when
  nothing that determines the grade has changed.

**Models**
- **Name a model, and it is served**: `grader.model: "Qwen"` finds a GGUF file (in
  `system.model_dirs`) or an Ollama model, starts `llama-server` with one slot per worker
  and the settings that architecture needs, and stops it afterwards (in the watcher: after
  two idle hours).
- **Any OpenAI-compatible server** (llama.cpp, vLLM, LM Studio) as a grading backend,
  with reasoning read from `reasoning_content`.

**Smaller things**
- Gradescope `.zip` exports can be dropped in `data/input/inbox/` unrenamed and unzipped;
  re-exports merge, with a student's newer submission replacing the older one.
- `grading_metadata.yaml` records each report's total, maximum, late deduction and final
  score.
- A test suite with made-up students: `uv run python tests/run_all.py`.

### Fixed

- The score validator had silently never run; it is replaced by one that checks every
  graded item against the rubric (maximum points, scores within range) before totals are
  computed.
- JSON sanitizing corrupted LaTeX beginning with `\b`, `\f`, `\n`, `\r` or `\t`
  (`\frac`, `\nabla`, `\theta`...) in grader output.
- The LaTeX-fix retry overwrote a resubmission's report, read a stale log, and dropped the
  student's extension.
- `--regrade` did not record the late penalty shown on the report.
- The audit flagged criterion names reused across rubric sections.
- LaTA's modules were loaded under two names (`src.lata` and `lata`), so some errors --
  notably cancelling a run -- were not caught where they should have been.

### Upgrading from v1.0.0

- Existing configs keep working. To use the new features:
  - `grader.model: "<name>"` instead of `model_name` + a server address, if you want LaTA
    to serve a GGUF model; `grading.concurrency: 4` for parallel grading. With an Ollama
    grader and `concurrency > 1`, set `OLLAMA_NUM_PARALLEL` (see Getting Started).
  - For the watcher, an `assignments:` list and a `watch:` section -- easiest with
    `python -m lata.setup_watch`. Keep it in a separate file (`config.watch.yaml`, which is
    git-ignored) if you also grade single assignments.
  - For Gradescope: `uv sync --extra gradescope`, `uv run playwright install chromium`, then
    `uv run python -m lata.gradescope login`.
- **Behaviour change:** when the config has an `assignments:` list, `grade.py` runs the
  watcher instead of grading a single assignment.
- Do not use your OpenAI-compatible server with Ollama's `repeat_penalty: 1.4`: on
  llama.cpp it breaks the JSON output (LaTA's served models use their own settings).

### Known limitations

- Gradescope has no public API for instructors; LaTA uses the same requests as its web
  pages, which Gradescope could change.
- LaTA cannot tell handwritten or invalid work from a real submission: review submissions
  after feedback goes out.
- Group submissions are graded and emailed for the first submitter only.
- Tested on macOS with Apple Silicon.

---

## v1.0.0 -- Initial public release

Gradescope export ingestion, LLM segmentation and grading against a rubric, LaTeX
feedback reports with late penalties and extra credit, a corrections workflow,
post-grading tools (audit, TA splits, email), and a companion Gradescope autograder.
