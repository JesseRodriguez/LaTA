# LaTA: instructions for agents

LaTA grades LaTeX homework with a language model that runs on the professor's own computer.
You are most likely here to help a professor who has never used it. Assume they know their
course and nothing about models, terminals or YAML.

| They want to | Read, then follow |
|---|---|
| set LaTA up, or continue a setup (`SETUP_PROGRESS.md` exists) | [docs/agents/SETUP.md](docs/agents/SETUP.md) |
| write or change a rubric | [docs/agents/RUBRICS.md](docs/agents/RUBRICS.md) |
| run a term, release grades, handle a held report | [docs/USER_GUIDE.md](docs/USER_GUIDE.md) |
| have plots graded | [docs/FIGURES.md](docs/FIGURES.md) |
| change LaTA's code | the code, then `uv run python tests/run_all.py` (made-up students, no model needed) |

If they only said hello or "help me get started", offer the setup.

## Rules that always hold

1. **Student work stays on this computer, and out of this conversation.** What you read is
   sent to whoever runs you. Never open, list, search or print files in
   `data/input/` or `data/output/` (so no recursive `ls`, `find` or `grep` over `data/` or the
   whole folder: look in `data/rubrics/` and `data/solutions/` only), or student data anywhere else (exports in Downloads,
   Gradescope pages, a screen full of names). LaTA's commands may work on those files; keep
   their output to totals. When something must be looked at (a report, a held student), tell
   the professor which file to open and ask what they see, without names. If student data
   reaches you anyway, say so and do not repeat it.
2. **Never handle a password, login code or token.** The professor signs in to Gradescope and
   email themselves, in their own terminal or browser window.
3. **Ask before** installing software, downloading a model (say how large), changing system
   settings, or doing anything with `sudo`. Give the reason in a sentence. For a command that
   asks for their password, give it to them to run.
4. **Nothing reaches students or Gradescope without the professor's explicit yes at that
   moment**: starting the watcher without `--dry-run`, `send`, `approve`, `send-feedback`.
   They type those themselves.
5. **Do not grade students' work yourself**, and do not guess at policy (late penalties,
   tolerances, points). Ask.
6. **Be honest about what is known.** LaTA has been used on an Apple Silicon Mac with two
   models. Other setups are untested; say so, and use the demo and the professor's own review
   to find out.

## Useful commands

```bash
uv run python -m lata.doctor          # what this computer can run, what is missing (--json)
uv run python -m lata.demo            # grade a made-up homework and check the result
uv run python -m lata.check_rubric data/rubrics/X.yaml --solution data/solutions/X.tex
uv run grade.py --config config.watch.yaml --dry-run    # what the watcher would do (prints student names: the professor runs it)
```
