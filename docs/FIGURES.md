# Grading Plots and Sketches

LaTA can grade the figures in a student's PDF -- plots, diagrams and sketches -- against a
rubric, the way it grades the LaTeX. It finds the figures in the PDF itself; students do not
have to mark pages or change how they submit. The grading model must accept images: a GGUF
with its `mmproj` file beside it (the reference setup's Qwen3.8-Flash-Next has one), or a
vision model in Ollama.

**Start in shadow mode** (the default): LaTA grades the figures but nothing reaches a report
or a grade. Compare its page of results with your own grading, adjust the rubric, and switch
to `grade` when you are satisfied.

## What changes in your workflow

| | Shadow mode | Grade mode |
|---|---|---|
| Students | nothing: no pages to mark, same `.tex` and PDF uploads | nothing |
| Rubric YAML | add a section with `figure:` for each plot | same |
| Reference figures | put them in a folder named after the solution | same |
| Gradescope outline | leave as it is; you still grade the plots there | move the plot points from the hand-graded question into LaTA's question (and into its "No .tex file" item, if it has one), so the assignment's total stays the same |
| Config | answer `shadow` when `lata.setup_watch` asks about the plots | answer `grade`; it leaves the plots out of `points_awarded_elsewhere` |

A Gradescope outline item per plot is not needed. LaTA enters one grade, on its own
question, with the plots included.

## Setting it up

**1. Give each plot its own rubric section**, with a `figure:` entry. Sections without one
are graded from the LaTeX as before.

```yaml
"Problem 2":
  - title: "Problem 2 (d)"                # graded from the LaTeX
    items: [...]

  - title: "Problem 2 (d) plot"           # graded from the figures in the PDF
    figure:
      reference: p2d.pdf                  # a correct figure (or a list), in the solution's folder
      asked: "Plot the explicit Euler and exact solutions for 0 to 5 years."
    items:
      - name: "Plot attached"
        points: 1
        description: "A plot of the no-harvesting solution is included."
      - name: "Exact solution shown"
        points: 1
        description: "The exact solution is on the same axes as the Euler solution."
      - name: "Correct Euler solution"
        points: 2
        description: "Starts at 3 at t=0, decreases without oscillating, and levels off at about 2 (1.9 to 2.1) by t=2."
```

| `figure:` field | |
|---|---|
| `reference` | file name(s) of a correct figure (PDF, PNG, JPG). Looked for in `paths.figures_dir`, then in the solution's folder (below). Optional, but recommended |
| `asked` | what the student was asked to draw, in a sentence. Values given here may appear in hints |

Keep each homework's figures in **a folder named after its solution**, so that names like
`p1a.png` can repeat from one homework to the next. The `.tex` can be beside the folder or in it:

```
data/solutions/
  ME461-HW4-SOLUTION.tex
  ME461-HW4-SOLUTION/
    p1a.png
    p2d.pdf
```

When that folder exists, LaTA looks nowhere else for the solution's figures (except in
`paths.figures_dir`, if set), so it never uses another homework's `p1a.png` by mistake. Without
one, figures are looked for beside the `.tex`. Subfolders work too: `reference: plots/p1a.png`.

**2. Choose the mode.** `lata.setup_watch` asks for each assignment whose rubric has plots, and
writes the answer into that assignment's entry. By hand, it goes in the config for all
assignments, or under one assignment's own `grading:`:

```yaml
grading:
  figures:
    mode: shadow      # off | shadow | grade
    hold: doubts      # grade mode: which reports wait for you (doubts | deductions | none)
```

| Mode | |
|---|---|
| `off` | figure sections are ignored |
| `shadow` | figures are graded for you only: `figures_review.html`, nothing in reports or grades |
| `grade` | figure sections count like any others: on the report, in the total, on Gradescope |

In `grade` mode the figure points are LaTA's, so take them out of
`late_penalties.points_awarded_elsewhere` and out of the hand-graded questions on
Gradescope. In `shadow` mode leave both as they are.

**3. Get the PDFs in.** The watcher with `source: gradescope` downloads the PDF of each
student it is about to grade. With the inbox, drop in the PDF assignment's export as usual;
its PDFs are now unpacked too (`data/input/<NAME>/pdfs/`).

## Looking over the results

`data/output/<NAME>_Feedback/figures_review.html` shows every figure LaTA graded beside what
it read off it and what it decided, with the reference figures at the top. Problems with
something to check come first; two checkboxes filter the list. It contains student work, so
keep it where it is.

In `grade` mode, a report is held (`held`, then `approve` or `regrade`) when:

- two readings of a figure disagreed, or the model was unsure (the item is credited meanwhile
  when they disagreed),
- a figure was found only on a whole page, not as a figure of its own,
- there was no PDF, or it could not be downloaded (that counts as a failed problem),
- text in a figure was addressed to the grader.

`hold: deductions` also holds every report that loses points on a figure, so that a person
confirms each deduction. `hold: none` holds only failures and possible prompt injection.

## How it works

1. **Find** (`src/lata/figures.py`) -- images and drawings on each page are located, boxed
   equations and tables excluded, and assigned to problems by the "Problem N" headings in the
   PDF. Figures that floated past the next heading are caught by comparing with the number of
   `\includegraphics` in that problem's LaTeX. A problem with no figures is offered those
   found elsewhere in the document.
2. **Grade** (`src/lata/figure_grader.py`) -- the model gets the rubric, the reference
   figures and the student's figures, each numbered. It picks the ones that answer each
   section, writes down what it reads off them -- labels, curves, values against the ticks --
   and only then decides whether each item is met.
3. **Check** -- if no figure answers a section, the model looks at whole pages before
   anything is called missing. Points come off for a figure that is there only if a second,
   separate reading agrees.
4. **Hints** say what to check. Sentences with values from the rubric are withheld; a hint can
   still describe in words what a curve should do, so read some before relying on them.

Results are saved per student in `debug/<student>/Problem_N_figures/` and reused until the
PDF, the rubric, the reference figures or the model changes.

## Writing rubric items for figures

What worked, and what did not, when these were tested against a term of TA-graded plots:

- **Say what a correct figure shows, in values readable from the axes**: where a curve starts
  and ends, where it levels off, a peak. "Correct plot" gives the model nothing to check.
- **The description is the standard, not the reference.** The reference is shown to the model
  as one correct example, so a plot that fits the description but differs from the reference
  is credited. When the instructor went over the disagreements, this was behind most of the
  plots LaTA should not have accepted. Look at the reference and write down each feature a
  wrong plot would get wrong (which curve is above, where it bends, when it levels off),
  then ask: could a wrong plot still fit this sentence? Leave out what a correct plot may
  do differently.
- **Give a tolerance.** "A slope of -2 (between -1.7 and -2.3)", "about 61 (60 to 62)".
  Without one, a curve that is slightly off is a coin toss.
- **One item per thing**, and a separate item for "Plot attached". When a plot is missing,
  every other item of its section is not met either, so make the section's points add up to
  what a missing plot should cost.
- **Replace "poor formatting" with checks anyone would agree on**: both axes labeled; curves
  sharing a plot can be told apart; initial and final times identified. "Font too small" or
  "not smooth" cannot be graded consistently, by the model or by several people.
- **Do not ask for exact counts of curves or points.** "Plots every second" should be "many
  closely spaced profiles (dozens), not just a handful".
- **Say what may differ**: other units, separate or shared axes, extra curves, a longer range.
- **Say when an item applies**: "every plot *that is attached* has labels on both axes".
- **Put extra-credit figures in a section of their own**, marked `is_extra_credit: true`.
- **Do not put answers in `asked`**: its values are treated as given and may appear in hints.
- In **corrections**, a missing plot can be made up if the student attempted the sub-problem
  it belongs to: scoring anything on `Problem 2 (d)`, such as its good-faith item, keeps
  `Problem 2 (d) plot` open. If that part is 0 too, neither can recover
  ([details](CORRECTIONS_WORKFLOW.md#zero-scored-items)).

An agent can write these items with you: see [docs/agents/RUBRICS.md](agents/RUBRICS.md).
Either way, read each figure item yourself before using it. `lata.check_rubric` makes a page
with the wording next to the reference figure.

## How well it works

Tested with the reference setup (Qwen3.8-Flash-Next UD-Q4_K_XL, Mac Studio M3 Ultra) on the
plots of a past numerical-methods course, eight assignments graded by several TAs. Prompts
and rubric tolerances were adjusted on one set of 90 problems; the table is from 177 problems
of students not in that set (only the wording about hints changed afterwards). About half
were chosen because a TA took points off, so errors are far more common here than in a class.

| Rubric items about | errors the TA marked that LaTA also marked | items the TA credited that LaTA did not |
|---|---|---|
| a plot being there | 28 of 31 | 2 of 210 (1.0%) |
| the result being right | 31 of 47 | 3 of 180 (1.7%) |
| a feature (a second curve, a range) | 17 of 24 | 3 of 125 (2.4%) |
| extra-credit plots | 25 of 31 | 0 of 17 |
| formatting (labels, readability) | 2 of 11 | 7 of 106 (6.6%) |
| **all** | **103 of 144 (72%)** | **15 of 638 (2.4%)** |

- **When it is wrong, it is usually lenient.** 133 of the 177 problems matched the TA on every
  item, 30 missed a deduction only, and 14 had at least one deduction the TA did not make.
- **The TAs were often the ones who were wrong.** The table counts every disagreement against
  LaTA. The instructor then judged all 56 from the figures alone, without seeing who had said
  what, and sided with LaTA on 36. Counting those for LaTA, it was right on 762 of 782 items
  (97.4%, against 92.8% in the table). Items on which LaTA and the TA agreed were not
  checked again, so a mistake both made is not counted.
- The second reading in step 3 changed little here: it removed two wrong deductions and two
  right ones.
- Showing the student's and the reference figure side by side in one image was no better than
  separate images (55 against 56 of 77 errors, 9 against 6 false deductions).
- **Formatting items did not work** as written for that course. See the advice above.
- **Made-up plots with known errors:** all 67 errors caught with no false deductions in 199
  items, on 58 clean submissions made with matplotlib. The prompts were developed against this
  set, so it shows what the model can read, not what to expect from students. Three figures
  with notes to the grader were flagged and gained nothing.
- **Time:** about 45 to 70 seconds per problem with figures, four at a time.
- **Hand-drawn sketches are essentially untested**: only two plots drawn in a hand-drawn style
  were tried, no scans or photos. Keep those in shadow mode until you have compared them
  yourself.

Expect results to differ for other courses, and use shadow mode to find out.
