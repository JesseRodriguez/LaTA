"""The rubric checker, doctor, demo and model list: what agents rely on when they set LaTA up."""
import contextlib, io, json, os, re, tempfile
from pathlib import Path
import fx
from fx import check
import yaml
from lata import check_rubric as C, demo as D, doctor, models, serving

ROOT = fx.LATA
os.chdir(tempfile.mkdtemp(prefix="lata-test-"))

print("rubric checker")
def lint(rubric, solution=r"\Prob{1} $x=12.3$, $r=0.25$ \Prob{2} y", figures=()):
    text = rubric if isinstance(rubric, str) else yaml.safe_dump(rubric)
    Path("r.yaml").write_text(text); Path("s.tex").write_text(r"\documentclass{article}\begin{document}" + solution + r"\end{document}")
    return C.check(Path("r.yaml"), Path("s.tex"), [Path(f) for f in figures])
item = lambda d="Did the student use $F=ma$?", n="Method.", p=1, **k: {"name": n, "points": p, "description": d, **k}
faith = item("Did the student give a good faith attempt?", "Good faith attempt")
one = lambda *items, title="Problem 1 (a)", **k: {"Problem 1": [{"title": title, "items": [*items, faith], **k}], "Problem 2": [{"title": "Problem 2", "items": [faith]}]}
has = lambda found, words: any(words in f for f in found)
r = lint(one(item()))
check(not r.errors and not r.warnings and sum(p["points"] for p in r.parts) == 3, "a good rubric passes without remarks")
check(has(lint({"Problem 3": [{"title": "Problem 3", "items": [faith]}]}).errors, "does not match a problem"), "a label that is not in the solution")
check(has(lint({"Problem 1": one()["Problem 1"]}).warnings, "nothing in it will be graded"), "a problem missing from the rubric")
bad = '"Problem 1":\n  - title: "Problem 1 (a)"\n    items:\n      - {name: "A", points: 1, description: "Did they find $\\%s$?"}\n'
check(has(lint(bad % "tau").errors, "backslash was lost"), "a single backslash that became a tab")
check(has(lint(bad % "gamma").errors, "written twice"), "a single backslash YAML refuses, with the reason")
check(has(lint('"Problem 1":\n  - {title: "Problem 1", items: []}\n"Problem 1":\n  - {title: "x", items: []}\n').errors, "appears twice"), "a repeated label")
check(has(lint(one(item(p=0))).errors, "positive number") and has(lint(one(item(), item())).errors, "have this name"), "points and names")
check(has(lint(one(item("Did the student obtain $x=12.3$?"))).warnings, "no tolerance"), "a value without a tolerance")
check(has(lint(one(item("Did the student obtain $x=13.2$ within 5 percent?"))).warnings, "13.2 not found"), "a value that is not in the solution")
check(not lint(one(item("Did the student obtain 25.0 percent within 5 percent?"))).warnings, "a fraction given as a percentage is found")
check(has(lint({"Problem 1": [{"title": "Problem 1", "items": [item()]}], "Problem 2": one()["Problem 2"]}).warnings, "no good-faith item"), "a part without a good-faith item")
plot = {"title": "Problem 1 (a) plot", "figure": {"reference": "p.pdf", "asked": "Plot x."},
        "items": [item("A plot is attached.", "Plot attached."), item("The plot is correct.", "Curve.", 2)]}
both = one(item()); both["Problem 1"].append(plot)
check(has(lint(both).errors, "p.pdf not found"), "a missing reference figure")
(Path("figs")).mkdir(); (Path("figs/p.pdf")).write_bytes((D.DEMO / "p2b.pdf").read_bytes())
r = lint(both, figures=["figs"])
check(not r.errors and has(r.warnings, "gives the grader nothing to check"), "a vague figure item")
page = C.write_page(r, Path("page.html")).read_text()
check("data:image/png;base64," in page and "The plot is correct." in page and "Could a correct plot fail it" in page, "the review page shows the figure beside the wording")
alone = {"Problem 1": [plot], "Problem 2": one()["Problem 2"]}
check(has(lint(alone, figures=["figs"]).warnings, "cannot be made up"), "a plot without a written part")
for f, s in ((D.DEMO / "rubric.yaml", D.DEMO / "solution.tex"), (ROOT / "data/rubrics/example_rubric.yaml", None)):
    r = C.check(f, s)
    check(not r.errors and not r.warnings, f"{f.name} in the repository is clean")

print("model list")
best = lambda gb: [(c.model.key, c.slots) for c in models.choices(gb)][:1]
check(best(206) == [("qwen3.8-flash-next-q4", 4)] and best(103) == [("qwen3.8-flash-next-iq3", 4)], "256 GB and 128 GB Macs")
check(best(77) == [("gpt-oss-120b", 4)] and best(51) == [("qwen3.8-27b-q8", 4)], "96 GB and 64 GB Macs")
check(best(24.5) == [("qwen3.8-27b-q4", 2)] and best(16) == best(None) == [], "a 24 GB card; nothing below")
check(serving.profile_for("qwen35")["chat_template_kwargs"] == {"reasoning_effort": "low"}, "Qwen3.8-27B does not think at its xhigh default")
found = serving.ModelCandidate("ollama", "gpt-oss:120b", haystack="gptoss120b")
serving.ollama_candidates = lambda host: [found]
cfg = {"system": {"model_dirs": ["none"], "grader": {"model": "gpt-oss", "ollama_options": {"temperature": 0.3}}}}
with contextlib.redirect_stdout(io.StringIO()):
    serving.prepare_grader(cfg, 1)
check(cfg["system"]["grader"]["ollama_options"]["num_ctx"] == 32768 and cfg["system"]["grader"]["ollama_options"]["temperature"] == 0.3,
      "an Ollama model named the short way gets a context long enough for the prompts")

print("doctor")
doctor.ollama_candidates = lambda host: []
def diagnose(text=None):
    if text is not None:
        Path("config.yaml").write_text(text)
    return doctor.diagnose(Path("config.yaml"))["checks"]
state = lambda checks, area: {c["status"] for c in checks if c["area"] == area}
check(state(diagnose(), "Config") == {"todo"}, "no config yet is a step to do, not a fault")
check(state(diagnose("a: [1"), "Config") == {"missing"}, "a config that is not YAML is")
check(state(diagnose((ROOT / "config.example.yaml").read_text().replace("Qwen3.8-Flash-Next\"", "no-such-model\"")), "Grading model") == {"missing"}, "the example config names a model that has to be downloaded")
r = C.check(D.DEMO / "rubric.yaml", D.DEMO / "solution.tex")
say = lambda mode: doctor.points(r, {"grading": {"figures": {"mode": mode}}})
check(say("shadow").startswith("18 points; 5 more") and say("grade") == "23 points, 5 of them for plots", "plots that do not count yet are not added to the points")
out = io.StringIO()
with contextlib.redirect_stdout(out):
    code = doctor.main(["--config", "config.yaml", "--json"])
check(code == 1 and set(json.loads(out.getvalue())) == {"hardware", "checks", "suggested_models"}, "--json is valid and the exit code tells")

print("demo")
def grade(wrong=(), broken=False):
    """The demo with a stand-in model that grades as expected, except for `wrong` items."""
    from lata import figure_grader as FG, grader as G
    from types import SimpleNamespace
    expected = {n: {tuple(i) for i in v} for n, v in yaml.safe_load((D.DEMO / "expected.yaml").read_text()).items()}
    def items(sections, who):
        name = next(n for n in expected if n in who or n.replace(" ", "_") in who)
        return [G.GradeItem(problem_group=s["title"], criterion_name=i["name"], max_score=i["points"], audit_reasoning="because", student_hint="Check it.",
                            score=0 if ((s["title"], i["name"]) in expected[name]) != ((name, i["name"]) in wrong) else i["points"])
                for s in sections for i in s["items"]]
    def save(folder, got, file):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / file).write_text(json.dumps({"items": [i.model_dump() for i in got]}))
    def chunk(self, problem_label, student_text, solution_text, rubric_items, student_id, **k):
        if broken:
            return []
        got = items(rubric_items, student_id); save(self.debug_dir / student_id / problem_label.replace(" ", "_"), got, "result.json"); return got
    def figs(self, label, sections, pdf, who, *a, **k):
        assert Path(pdf).exists()
        got = items(sections, who); save(self.g.debug_dir / who / f"{label} figures".replace(" ", "_"), got, "figure_result.json")
        return got, SimpleNamespace(review=[], evidence=[], looks=1, failed=False)
    G.LatexGrader.grade_chunk, FG.FigureGrader.grade_items = chunk, figs
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = D.main(["--config", "demo.yaml"])
    return code, out.getvalue()
Path("demo.yaml").write_text(yaml.safe_dump({"system": {"ollama_host": "http://127.0.0.1:9/v1", "segmenter": {"model_name": "x"},
                                                        "grader": {"base_url": "http://127.0.0.1:9/v1", "model_name": "fake", "backend": "openai"}}}))
code, out = grade()
check(code == 0 and "51 of 51" in out and "✅ Everything works." in out, "a model that grades well passes")
check(len(list(Path("demo_run/data/output/DEMO_Feedback").glob("Feedback_*.pdf"))) == 3, "and the three reports are there")
code, out = grade({("Ada Right", "Correct emptying time."), ("Ben Slip", "Correct curve."), ("Cam Partial", "Plot attached.")})
check(code == 1 and "48 of 51" in out and "taken off, but the work is right" in out and "given, but the work is wrong" in out, "one that does not is refused, with the differences")
code, out = grade(broken=True)
check(code == 1 and "could be graded" in out and "as expected" not in out, "a model that does not answer is reported as that, not as bad grades")
Path("mine").mkdir()
try:
    D.build(Path("mine")); kept = False
except SystemExit:
    kept = Path("mine").exists()
check(kept, "a folder the demo did not make is never deleted")

print("guides")
docs = [ROOT / "AGENTS.md", ROOT / "README.md", *(ROOT / "docs").rglob("*.md")]
broken = [f"{d.name}: {l}" for d in docs for l in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", d.read_text())
          if not l.startswith(("http", "mailto")) and not (d.parent / l).exists()]
check(not broken, f"links between the guides work {broken or ''}")
slug = lambda h: re.sub(r"[^\w\- ]", "", h.strip().lower().replace("`", "")).replace(" ", "-")
broken = [f"{d.name}: {l}#{a}" for d in docs for l, a in re.findall(r"\]\(([^)#\s]*)#([^)]+)\)", d.read_text()) if not l.startswith("http")
          and a not in {slug(h) for h in re.findall(r"^#+ (.*)$", ((d.parent / l) if l else d).read_text(), re.M)}]
check(not broken, f"and so do links to sections {broken or ''}")
used = {m for d in docs for m in re.findall(r"python -m lata\.(\w+)", d.read_text())}
check(all((ROOT / f"src/lata/{m}.py").exists() for m in used), "every command the guides give exists")
deny = json.loads((ROOT / ".claude/settings.json").read_text())["permissions"]["deny"]
check({"Read(./data/input/**)", "Read(./data/output/**)"} <= set(deny), "Claude Code may not read student work")
fx.done()
