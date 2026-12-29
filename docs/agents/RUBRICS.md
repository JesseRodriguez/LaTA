# Writing a rubric: a guide for agents

You are turning a homework assignment and its reference solution into the YAML rubric LaTA
grades with. The style below is the one that has worked best over two courses. A finished
example, with a plot, is in [`examples/demo/`](../../examples/demo): assignment, solution,
rubric and what the rubric should catch.

In a trial, an agent that had only this guide and a solution wrote a 66-point rubric (plus a
plot) for a homework that had already been graded with the instructor's own. Graded again with
the agent's rubric, 8 submissions scored within 5 percentage points of the original every time,
2.7 on average. That is one homework; the review below still matters.

You need the **assignment**, the **reference solution** (`.tex`) and, for each plot, a
**correct figure** (PDF or PNG). Never open anything in `data/input/` or `data/output/`:
those hold student work. If the professor wants the rubric adjusted after grading, ask them
to describe the problem in their own words.

## How the rubric is used

Knowing this explains every rule below.

- A local language model grades **one problem at a time**. It sees that problem of the
  solution, that problem of the rubric, and the student's LaTeX for it. It does not see the
  assignment, the other problems or this guide.
- Each item is **all or nothing**: full points or zero. Partial credit comes from having
  several small items.
- The model is told to be strict and to follow the wording. What you do not write, it
  decides for itself, differently from student to student.
- `name` is printed on the student's report. `description` is not, so it can hold answers.
- A section (`Problem 1 (a)`) that scores 0 on the first pass **cannot earn points in
  corrections**. That is what the good-faith item is for.

## Steps

1. **Read the assignment and the whole solution.** List the parts, what each asks for, the
   points if given, and which ask for a plot or sketch.
2. **Check the solution as you go.** Redo the arithmetic that rubric values will rest on. If
   something looks wrong or two values disagree, stop and ask; do not write around it.
3. **Ask the professor**, in one message, only what the files do not answer. Usually:
   - points per part, if the assignment does not say (offer a split);
   - the tolerance on numbers (offer 5 percent, tighter where a wrong answer lies close by);
   - whether a later value that follows correctly from an earlier mistake earns its points
     (offer no: the method items already reward it);
   - whether a correct final answer without work earns the method items (offer no);
   - other methods, assumptions or conventions to accept, if you can see that there are any;
   - whether plots are to be graded, a correct figure for each, and how the part's points are
     split between the written work and the plot (offer a split).
4. **Write** `data/rubrics/<NAME>_rubric.yaml`.
5. **Check it**, and fix every error. Look at each warning; some will be fine as they are.
   ```bash
   uv run python -m lata.check_rubric data/rubrics/<NAME>_rubric.yaml --solution data/solutions/<NAME>.tex --total <POINTS>
   ```
6. **Test it in your head** against four students: a perfect one who used another valid
   method; one with a slip early on who carried it through correctly; one who wrote only a
   correct final answer; one who left the part blank. If an item gives an unfair or unclear
   result for any of them, reword it.
7. **Review it with the professor**: the point table first, then anything you were unsure of,
   then **every figure item, one at a time** ([below](#figure-items-must-be-reviewed)).

## Format

```yaml
"Problem 1":                                  # must match the solution's \Prob{1} or \section{Problem 1}
  - title: "Problem 1 (a)"                    # one section per part, always "Problem N (x)"
    items:
      - name: "Correct water balance."
        points: 1
        description: "Did the student set the rate of change of the water volume equal to minus the outflow through the hole, obtaining $A\\,dh/dt=-a\\sqrt{2gh}$ or an equivalent equation?"
      - name: "Correct water height."
        points: 2
        description: "Did the student separate variables, apply $h(0)=h_0$, and obtain $h(t)=\\left(\\sqrt{h_0}-\\frac{a}{2A}\\sqrt{2g}\\,t\\right)^2$ or an algebraically equivalent expression, with or without numbers substituted?"
      - name: "Good faith attempt on problem 1(a)"
        points: 1
        description: "Did the student give a good faith attempt to solve problem 1(a) (i.e. do anything at all beyond setting it up)? Be lenient with this criterion."
```

- **Inside double quotes, write every LaTeX backslash twice** (`\\frac`). A single `\t` or
  `\n` silently becomes a tab or a line break; the checker catches this.
- A problem without parts is one section titled `"Problem 3"`. Sub-parts are
  `"Problem 2 (a)(ii)"`.
- `is_extra_credit: true` on an item adds points on top of the total. Extra credit does not
  exist in corrections.

## What good items look like

**Size.** Usually three to six items per part, 1 point each, 2 for the main result; 20 to 30
words in a description. A part worth more than about 8 points gets more items (up to ten or
so), not bigger ones: a 5-point item is 5 points lost for one slip. Items follow the order of
the solution.

**One check per item, phrased "Did the student ...?"** Give the method, an intermediate
value, the final value and the interpretation an item each, so that one slip costs one item.

**Say what counts, then what else counts.**

| Kind of item | Pattern |
|---|---|
| Method | "Did the student use *[relation]*, or an equivalent *[form, balance, convention]*, to find *[quantity]*?" |
| Value | "Did the student obtain *$x=12.3$ kPa* within 5 percent of the reference-solution value after conversion to matching units?" |
| Expression | "Did the student obtain *$...$* or an algebraically equivalent expression?" |
| Concept | "Did the student conclude *[claim]* and explain that *[the reason that must be there]*?" |
| Attempt | the good-faith item, word for word as above |

- **Numbers need the value and a tolerance.** Name exceptions: temperatures compared in
  kelvin, a value that must be exact, an integer.
- **No likely wrong answer may fall inside the tolerance.** Work out what the common mistakes
  give. If forgetting a correction gives 1916 where 1954 is right, 5 percent accepts it; use
  1 percent there, and tell the professor why.
- **Do not charge the method for a wrong number**: "Judge the method only; the numerical value
  is graded separately." Whether later values may carry an earlier mistake is the professor's
  choice, and the item should say which: "or a value that follows correctly from the
  student's own result in part (a)", or "A value that differs because of an earlier mistake
  does not meet this item."
- **If a correct final answer is enough, say so**: "If the student found the exit temperature
  correctly, that is sufficient as well." Otherwise a student who skipped a step loses it.
- **If words are enough, say so**: "A correct explanation in words is sufficient; no equation
  is required." The model is told not to accept words where it expects a derivation.
- **Accept what is right but different**: other symbols, sign conventions, units, an
  algebraic rearrangement, a table instead of a hand calculation.

**Good faith.** Every part ends with a good-faith item, worth about a third of the points of
that written section (at least 1; a plot's own section is not counted and has none). A student who tried then keeps something and can make up the rest in
corrections; one who left it blank gets 0.

**Avoid**: "Is the answer correct?" (which, how close?); "clear", "neat", "well organized";
two questions joined by "and" that could have different answers; requirements the assignment
did not state; the word "reference solution" as the only standard.

## Figure items

A plot or sketch gets **a section of its own**, titled after the part it belongs to. It is
graded from the student's PDF by the same model looking at the image. Only do this if the
professor wants plots graded and the model can see images (`lata.doctor` says); how it works
and how reliable it is: [FIGURES.md](../FIGURES.md).

```yaml
  - title: "Problem 2 (b) plot"
    figure:
      reference: p2b.pdf                      # in the solution's folder; or a list
      asked: "Plot the capacitor voltage v(t) from t = 0 to 2.5 s."
    items:
      - name: "Plot attached."
        points: 1
        description: "A plot of voltage against time is included."
      - name: "Correct curve."
        points: 3
        description: "The curve starts at 0 V at t = 0, rises steeply at first and ever more slowly after that (no straight line, no overshoot), passes about 3.2 V (2.8 to 3.5) at 0.5 s, and levels off just under 5 V (4.8 to 5) by 2.5 s. Extra curves or marked points are fine."
      - name: "Axes labeled."
        points: 1
        description: "Both axes of the plot that is attached have a label naming the quantity (time and voltage, in words or symbols). Units are not required."
```

Reference figures go in a folder named after the solution: `data/solutions/HW1/p2b.pdf` for
`data/solutions/HW1.tex`. When it exists, LaTA looks only there.

**The description is the standard, not the reference figure.** The model accepts any plot
that fits the words, even one that plainly differs from the reference. When the author went
over LaTA's mistakes, this was behind most of the plots it should not have accepted. So:

1. **Look at the reference figure yourself** (open the image) and write down what makes it
   right: where each curve starts and ends, slopes, crossings, peaks, asymptotes, which curve
   is above which, straight or curved, how many there are.
2. **List the wrong plots students are likely to make** (sign error, wrong rate, axes swapped,
   wrong branch, log for linear, only one of two curves). Each must break at least one phrase
   of your description.
3. **Give values that can be read off the axes, each with a range**: "about 61 (60 to 62)",
   "a slope of -2 (-1.7 to -2.3)". Take them from the solution's numbers, not by eye. If a
   sketch without numbers is acceptable, describe the shape and order first and add "if the
   axis has numbers, ...".
4. **Say what may differ**: units, axis range, colors, extra curves, one plot or several.
   Without this, a correct but different plot can fail.
5. **One item per thing**, with "Plot attached." first. If there are more things than points,
   leave out the least important or ask for another point; do not pack them into one item. If nothing is attached, every item of
   the section is lost, so the section's points are the price of a missing plot.
6. **Write as statements** ("The curve starts at ..."), not about the student.
7. **Formatting only as facts** anyone would agree on: "both axes are labeled", "the two
   curves can be told apart". Not "readable", "neat" or exact counts of points.
8. **No answers in `asked`**: what it says may be repeated to students in hints.
9. **Keep written and figure items apart.** The written section is graded without seeing the
   figure, and the figure section without the LaTeX. A conclusion students may write on the
   plot itself ("state 3 is the sonic point") belongs in the figure section.

In corrections, a missing plot can be made up if the student attempted the written part it
belongs to, so give that part (here `Problem 2 (b)`) its own section with a good-faith item.

### Figure items must be reviewed

The professor must read the wording of **every figure item** before it is used. Do not skip
this, and do not fold it into "does the rubric look right?". The checker writes
`data/rubrics/<NAME>_rubric_figures.html`, with each reference figure beside its items. Have
the professor open it (or show them the figure), then go through the items **one at a time**:

> **Problem 2 (b) plot, "Correct curve." (3 points).** LaTA will accept *any* plot that fits
> these words: "The curve starts at 0 V at t = 0, rises steeply at first ..."
> - It would reject: a discharge curve; a straight line; a curve that levels off at 4 V.
> - It would accept: other colors or units, a longer time range, a marker at 4 V.
> - Can you think of a wrong plot from past years that would still fit? A correct one that
>   would not?

Change the wording with their answers and show it again. Record that it was done with a
comment above the section: `# Figure items reviewed by the instructor, 2026-10-02`. If they
have no time now, leave `grading.figures.mode: shadow` (the default), in which figures affect
no grade, and tell them that is why.

## Hand over

If the rubric has figure sections, say plainly **whether they count yet**. In shadow mode (the
default) LaTA's total leaves them out and the professor still grades those plots by hand; to
count them, set `grading.figures.mode: grade` and follow
[the workflow table](../FIGURES.md#what-changes-in-your-workflow).

Give the professor the point table, the list of anything you decided for them (tolerances,
accepted alternatives, point splits), and the advice to grade two or three real submissions
first and read those reports before the rest of the class is graded.
