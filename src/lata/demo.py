# LaTA Grading System - Automated grading workflow using open-source LLMs.
# Copyright (C) 2026 Jesse A. Rodriguez
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.
"""
Grades a made-up homework with the configured grading model, start to finish, and compares
the result with what a careful grader would take off:

    uv run python -m lata.demo                    # --config FILE, --model NAME, --concurrency N

Three invented students (one right, one with four mistakes and a wrong plot, one who left
parts blank) go through the real pipeline: export, model server, grading, plots, PDF
reports. Everything is written to demo_run/, which can be deleted. No email is sent and
Gradescope is not contacted. Exits with 1 if the grades are not good enough to go on.
"""

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Dict, List, Set, Tuple

import yaml

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "examples" / "demo"
NAME = "DEMO"
STUDENTS = {"Ada Right": "ada_right", "Ben Slip": "ben_slip", "Cam Partial": "cam_partial"}
Item = Tuple[str, str]          # section title, item name


def demo_config(config: dict, model: str = None, concurrency: int = None) -> dict:
    """The user's model settings with the demo's assignment."""
    system = dict(config.get("system") or {})
    if model:
        system["grader"] = {"model": model}
    # Relative to the folder the config is in, which the demo leaves
    if system.get("model_dirs"):
        system["model_dirs"] = [str(Path(os.path.expanduser(str(d))).resolve()) for d in system["model_dirs"]]
    if os.path.sep in str(system.get("llama_server") or ""):
        system["llama_server"] = str(Path(os.path.expanduser(system["llama_server"])).resolve())
    grading = config.get("grading") or {}
    return {
        "system": system,
        "paths": {"export_dir": f"data/input/{NAME}", "inbox": "data/input/inbox", "rubric_file": "rubric.yaml",
                  "solution_file": "data/solutions/solution.tex", "rubrics_dir": "data/rubrics", "templates_dir": "templates"},
        "grading": {"assignment_name": NAME, "subject": "Engineering", "anonymize": False, "skip_previously_graded": False,
                    "concurrency": concurrency or grading.get("concurrency") or 1, "resume_partial": False,
                    "injection_screen": grading.get("injection_screen", True), "figures": {"mode": "grade", "hold": "none"},
                    "late_penalties": {"enabled": False, "penalty_per_day": 0.2, "due_date": "2026-01-17 07:59:59", "points_awarded_elsewhere": 0},
                    "error_handling": grading.get("error_handling") or {}},
        "email": {},
    }


def build(folder: Path):
    """Lay the made-up homework out the way a Gradescope export is unpacked."""
    if folder.exists():
        if not (folder / ".lata-demo").exists():
            raise SystemExit(f"❌ {folder} exists and was not made by this demo; move it away first.")
        shutil.rmtree(folder)
    export = folder / "data" / "input" / NAME
    (export / "pdfs").mkdir(parents=True)
    (folder / ".lata-demo").write_text("Made by `python -m lata.demo`; safe to delete.\n")
    for d in ("rubrics", "solutions"):
        (folder / "data" / d).mkdir()
    shutil.copytree(ROOT / "templates", folder / "templates")
    shutil.copy(DEMO / "rubric.yaml", folder / "data" / "rubrics")
    for f in ("solution.tex", "p2b.pdf"):
        shutil.copy(DEMO / f, folder / "data" / "solutions")
    tex, pdf = {}, {}
    for i, (name, stem) in enumerate(STUDENTS.items(), 1):
        who = {":submitters": [{":name": name, ":sid": str(i), ":email": f"{stem}@example.edu"}], ":created_at": "2026-01-16 20:00:00.000000000 Z"}
        tex[f"submission_{i}"], pdf[f"submission_{100 + i}"] = who, who
        (export / f"submission_{i}").mkdir()
        shutil.copy(DEMO / "students" / f"{stem}.tex", export / f"submission_{i}" / "homework.tex")
        shutil.copy(DEMO / "students" / f"{stem}.pdf", export / "pdfs" / f"{100 + i}.pdf")
    (export / "submission_metadata.yml").write_text(yaml.safe_dump(tex))
    (export / "pdf_submission_metadata.yml").write_text(yaml.safe_dump(pdf))


def not_met(folder: Path) -> Dict[str, Dict[Item, str]]:
    """{student: {item that lost its points: the grader's reason}} from the run's saved results."""
    out = {}
    for name in STUDENTS:
        items = {}
        for d in (folder / f"data/output/{NAME}_Feedback/debug").glob(f"{name} (*"):
            for f in [*d.rglob("result.json"), *d.rglob("figure_result.json")]:
                items.update({(i["problem_group"], i["criterion_name"]): i.get("audit_reasoning", "")
                              for i in json.loads(f.read_text())["items"] if i["score"] < i["max_score"]})
        out[name] = items
    return out


def graded(folder: Path) -> int:
    """How many rubric items the run's saved results cover."""
    debug = folder / f"data/output/{NAME}_Feedback/debug"
    return sum(len(json.loads(f.read_text())["items"]) for f in [*debug.rglob("result.json"), *debug.rglob("figure_result.json")])


def compare(got: Dict[str, Dict[Item, str]], figures: bool = True) -> Tuple[int, List[str]]:
    """(items checked, what differs from the expected grades)."""
    rubric = yaml.safe_load((DEMO / "rubric.yaml").read_text())
    every: Set[Item] = {(s["title"], i["name"]) for v in rubric.values() for s in v if figures or not s.get("figure") for i in s["items"]}
    wrong = []
    for name, lost in yaml.safe_load((DEMO / "expected.yaml").read_text()).items():
        lost = {tuple(x) for x in lost} & every
        for item in sorted(every):
            taken = item in got.get(name, {})
            if taken != (item in lost):
                wrong.append(f"{name}, {item[0]}, \"{item[1]}\": points " +
                             (f"taken off, but the work is right. Its reason: {' '.join(got[name][item].split())[:200]}" if taken else "given, but the work is wrong"))
    return len(every) * len(STUDENTS), wrong


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Grade a made-up homework with the configured model and check the grades")
    ap.add_argument("--config", type=Path, default=Path("config.yaml"))
    ap.add_argument("--model", help="grade with this model instead of the config's")
    ap.add_argument("--concurrency", type=int, help="problems graded at once (default: the config's)")
    ap.add_argument("--dir", type=Path, default=Path("demo_run"))
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)          # so that a log file can be followed
    config = (yaml.safe_load(a.config.read_text()) or {}) if a.config.exists() else {}
    if not a.config.exists() and not a.model:
        print(f"❌ {a.config} does not exist. Create it, or name a model: --model \"Qwen\"")
        return 1
    config = demo_config(config, a.model, a.concurrency)
    from lata.pipeline import GradingOptions, grade_assignment
    from lata.serving import sees_images
    try:
        figures = sees_images(config) is not False
    except RuntimeError as e:
        print(f"❌ {e}")
        return 1
    if not figures:
        print("🖼️  This model cannot see images: the plot is left out.")
        config["grading"]["figures"]["mode"] = "off"
    folder = a.dir.resolve()
    build(folder)
    (folder / "config.yaml").write_text(yaml.safe_dump(config))
    home = Path.cwd()
    os.chdir(folder)
    print(f"📁 Everything is written to {folder}; file names below are inside it.\n")
    started = time.time()
    try:
        result = grade_assignment(config, "config.yaml", GradingOptions(concurrency=config["grading"]["concurrency"], dashboard=False))
    finally:
        os.chdir(home)
    if result.error or result.interrupted:
        print(f"\n❌ The demo did not finish: {result.error or 'stopped'}")
        return 1
    minutes = (time.time() - started) / 60
    failed = [f"{o.name}: {', '.join(o.hold_reasons())}" for o in result.outcomes.values() if o.report is None or o.failed_problems]
    total, wrong = compare(not_met(folder), figures)
    if not failed and graded(folder) != total:
        failed = [f"{graded(folder)} rubric items were graded instead of {total}"]
    print("\n" + "=" * 80)
    for line in failed:
        print(f"❌ {line}")
    if not failed:
        print(f"{total - len(wrong)} of {total} rubric items graded as expected, in {minutes:.0f} min including loading the model")
        for w in wrong:
            print(f"  ✗ {w}")
    print(f"Reports: {folder / 'data' / 'output' / (NAME + '_Feedback')}/Feedback_*.pdf")
    good = not failed and len(wrong) <= 2
    print(("✅ Everything works." if not wrong else "✅ Everything runs. Read the difference(s) above and judge who is right.") if good
          else f"❌ Not everything could be graded; see above, and {folder / 'data' / 'output' / (NAME + '_Feedback')}/llama_server.log if there is one." if failed
          else "❌ Too many differences: do not grade students with this model and these settings.")
    if good:
        print("This shows that the setup works, not how well it will grade your homework: check its first real grades yourself.")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
