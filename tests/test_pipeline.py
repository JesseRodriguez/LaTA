"""Plain grade.py (one assignment): inbox unpacking, reports, late penalties, --regrade."""
import runpy, sys
from pathlib import Path
import yaml
import fx
from fx import check

def single(c):
    c['paths'].update(export_dir="data/input/HWX", rubric_file="HWX_rubric.yaml", solution_file="data/solutions/HWX-SOLUTION.tex")
    c['grading']['assignment_name'] = "HWX"
    c['grading']['late_penalties'].update(enabled=True, due_date="2026-10-01 07:59:59")
def run(*args):
    sys.argv = ["grade.py", *args]
    runpy.run_path(str(fx.LATA / "grade.py"), run_name="__main__")
    return yaml.safe_load(open("data/output/HWX_Feedback/grading_metadata.yaml"))

for regrade in (False, True):
    fx.workdir(single); fx.assets("HWX"); fx.patch_grader()
    fx.tex_zip(Path("data/input/inbox/t.zip"), {1: ("Jane Doe", "1", "2026-10-01 06:00:00"), 2: ("John Smith", "2", "2026-10-02 09:00:00")})
    fx.pdf_zip(Path("data/input/inbox/p.zip"), {11: ("Jane Doe", "1", "2026-10-01 06:30:00"), 12: ("John Smith", "2", "2026-10-02 08:00:00")})
    if not regrade:
        meta = run()
        check(sorted(p.name for p in Path("data/output/HWX_Feedback").glob("*.pdf")) == ["Feedback_Jane_Doe.pdf", "Feedback_John_Smith.pdf"], "reports generated")
        check(meta["Jane_Doe"]["late_penalty"] == 0 and meta["John_Smith"]["late_penalty"] == 0.4, "Jane on time, John 25h late -> 2 days -> 40%")
        check(meta["John_Smith"]["final_score"] == 6.0 and meta["John_Smith"]["max_score"] == 10.0, "final and max score recorded")
    else:
        meta = run("--regrade", "John Smith")
        check(meta["John_Smith"]["late_penalty"] == 0.4 and meta["John_Smith"]["final_score"] == 6.0,
              "--regrade with no earlier record still records the penalty and final score")

# grader.model alone: the model has no name or address until LaTA has started its server
from lata.reporter import LatexReporter
cfg = yaml.safe_load(open("config.yaml")) if Path("config.yaml").exists() else yaml.safe_load(open("config.watch.yaml"))
cfg["system"]["grader"] = {"model": "Qwen"}
cfg["grading"].setdefault("error_handling", {})["fix_latex_errors"] = True
try:
    LatexReporter(output_dir="data/output/X", config_path="config.yaml", config=cfg); ok = True
except KeyError as e:
    ok = False
check(ok, "a model named only with grader.model does not stop grade.py")
import runpy, sys, zipfile
def texonly(c):
    c['paths'].update(export_dir="data/input/HWN", rubric_file="HWN_rubric.yaml", solution_file="data/solutions/HWN-SOLUTION.tex")
    c['grading'].update(assignment_name="HWN", pdf_assignment=False)
    c['grading']['late_penalties'].update(enabled=True, penalty_per_day=0.2, due_date="2026-09-30 09:00:00", points_awarded_elsewhere=0)
def cli():
    sys.argv = ["grade.py"]
    try:
        runpy.run_path(str(fx.LATA / "grade.py"), run_name="__main__")
        return 0
    except SystemExit as e:
        return e.code
wd = fx.workdir(texonly); fx.assets("HWN"); fx.patch_grader()
fx.tex_zip("data/input/inbox/t.zip", {1: ("Jane Doe", "1", "2026-09-30 10:00:00")})
fx.check(cli() == 0 and yaml.safe_load(open("data/output/HWN_Feedback/grading_metadata.yaml"))["Jane_Doe"]["late_penalty"] == 0.2,
         "pdf_assignment: false grades .tex files alone, late by their own time")
cfg = yaml.safe_load(open("config.yaml")); del cfg["grading"]["pdf_assignment"]; yaml.safe_dump(cfg, open("config.yaml", "w"))
fx.check(cli() == 1, "otherwise a missing PDF export stops the run, with an exit code that says so")
fx.done()
