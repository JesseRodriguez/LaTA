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
Checks a rubric before anything is graded with it:

    uv run python -m lata.check_rubric data/rubrics/HW1_rubric.yaml --solution data/solutions/HW1.tex

Errors would stop or silently spoil grading (a problem label that does not match the
solution, a lost backslash, a missing reference figure). Warnings are worth a look: an item
with a value but no tolerance, a value that is not in the solution, a part without a
good-faith item. Exits with 1 if there are errors.

Rubrics with figure sections also get a page (<rubric>_figures.html, beside the rubric) with
each reference figure next to the wording of its items. The instructor should read it: the
wording is what decides which plots are accepted.
"""

import argparse
import base64
import contextlib
import io
import re
import sys
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from typing import Dict, List, Optional

import yaml

from lata.rubric import is_figure_section, part_id, reference_names, related_parts, solution_figures_dir

ITEM_KEYS = {"name", "points", "description", "is_extra_credit"}
SECTION_KEYS = {"title", "items", "figure"}
FIGURE_KEYS = {"reference", "asked"}

NUMBER = re.compile(r"(?<![\w.])\d+(?:,\d{3})*(?:\.\d+)?")
TOLERANCE = re.compile(r"within|percent|\\?%|\bto\b|between|about|approximately|roughly|at least|at most|tolerance|"
                       r"\\pm|±|above|below|near|exact", re.IGNORECASE)
VAGUE = re.compile(r"\b(looks? (?:right|good|correct)|(?:well|properly|nicely|poorly|correctly) formatted|(?:good|poor|bad|proper) "
                   r"formatting|neat(?:ly)?|professional(?:ly)?|(?:is|are) (?:the )?(?:plot|graph|figure|curve|answer|solution)s? correct|"
                   r"(?:plot|graph|figure|curve|answer|solution)s? (?:is|are) (?:correct|right|good)|correct (?:plot|graph|figure|curve|sketch)|(?:matches|same as|like) the (?:reference|solution))\b", re.IGNORECASE)


@dataclass
class Report:
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    parts: List[dict] = field(default_factory=list)       # title, points, extra, good_faith, items, figure
    figures: List[dict] = field(default_factory=list)     # the figure sections, for review


class _Loader(yaml.SafeLoader):
    """SafeLoader that refuses repeated keys: YAML would silently keep only the last."""


def _mapping(loader, node):
    seen = set()
    for k, _ in node.value:
        key = loader.construct_object(k, deep=True)
        if key in seen:
            raise yaml.constructor.ConstructorError(None, None, f"{key!r} appears twice; only the last would be used",
                                                    k.start_mark)
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep=True)


_Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def solution_problems(tex: str) -> Optional[Dict[str, str]]:
    """{label: LaTeX} as the grader will split the solution, or None if it has no problem
    markers (it then takes a model to split it)."""
    from lata.ingest import process_latex_content
    from lata.segmenter import LatexSegmenter
    seg = LatexSegmenter(config={"system": {"ollama_host": "http://localhost:11434/v1", "segmenter": {"model_name": "none"}}})

    class NoMarkers(Exception):
        pass

    def no_model(_):
        raise NoMarkers
    seg._segment_with_llm = no_model
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return {c.label: c.content for c in seg.segment_submission(process_latex_content(tex)).chunks}
    except NoMarkers:
        return None


def _values(text: str) -> List[str]:
    text = re.sub(r"\\,|\\!|\{,\}|\\;", "", text)
    return [n.replace(",", "") for n in NUMBER.findall(text)]


def _in_solution(token: str, known: List[float]) -> bool:
    v = float(token)
    return any(abs(v - k * f) <= max(0.005 * abs(k * f), 1e-12) for k in known for f in (1, 100))     # 0.303 = 30.3 percent


def check(rubric_file: Path, solution_file: Optional[Path] = None, figure_dirs: Optional[List[Path]] = None) -> Report:
    out = Report()
    err, warn = out.errors.append, out.warnings.append
    try:
        rubric = yaml.load(Path(rubric_file).read_text(), Loader=_Loader)
    except yaml.YAMLError as e:
        hint = ("  (inside double quotes every LaTeX backslash is written twice: \"$\\\\gamma$\")"
                if "escape" in str(e) else "")
        err(f"not valid YAML: {' '.join(str(e).split())}{hint}")
        return out
    if not isinstance(rubric, dict) or not rubric:
        err("the file must map problem labels (\"Problem 1\":) to lists of sections")
        return out

    problems = None
    if solution_file:
        problems = solution_problems(Path(solution_file).read_text())
        if problems is None:
            warn("the solution has no \\Prob{1} or \\section{Problem 1} markers: a model will have to split it, "
                 "and the labels could not be checked here")
        else:
            for label in rubric:
                if label not in problems:
                    err(f"{label!r} does not match a problem in the solution ({', '.join(problems)})")
            for label in problems:
                if label not in rubric:
                    warn(f"{label!r} is in the solution but not in the rubric: nothing in it will be graded")
    dirs = list(figure_dirs or []) + ([solution_figures_dir(solution_file)] if solution_file else [])

    titles, written = set(), set()
    for label, sections in rubric.items():
        for s in sections if isinstance(sections, list) else []:
            if isinstance(s, dict) and not is_figure_section(s) and any(
                    not i.get("is_extra_credit") for i in s.get("items") or [] if isinstance(i, dict)):
                written.add(part_id(s.get("title"))[0])
    for label, sections in rubric.items():
        if not isinstance(sections, list) or not all(isinstance(s, dict) for s in sections):
            err(f"{label}: must be a list of sections, each starting with \"- title:\"")
            continue
        known = [float(x) for x in _values((problems or {}).get(label, ""))]
        for s in sections:
            title, items = s.get("title"), s.get("items")
            where = title or f"{label}, a section without a title"
            if not title:
                err(f"{where}: needs a title, such as \"{label} (a)\"")
            elif title in titles:
                err(f"{where}: two sections have this title; their scores would be merged")
            titles.add(title)
            part = part_id(title)[0]
            if title and part is None:
                warn(f"{where}: titles should start like \"{label} (a)\"; corrections go by the number and letter")
            elif title and re.fullmatch(r"Problem\s+\d+", str(label)) and re.match(r"\d+", part).group(0) != label.split()[-1]:
                err(f"{where}: is listed under {label}")
            for k in set(s) - SECTION_KEYS:
                warn(f"{where}: unknown field {k!r} is ignored")
            if not isinstance(items, list) or not items or not all(isinstance(i, dict) for i in items):
                err(f"{where}: needs a list of items")
                continue
            figure = is_figure_section(s)
            names, points, extra, faith = set(), 0.0, 0.0, 0.0
            for i in items:
                name, desc, pts = i.get("name"), i.get("description"), i.get("points")
                at = f"{where}, \"{name}\""
                for k in ("name", "description"):
                    if not isinstance(i.get(k), str) or not i[k].strip():
                        err(f"{at}: needs a {k}")
                if isinstance(pts, bool) or not isinstance(pts, (int, float)) or pts <= 0:
                    err(f"{at}: points must be a positive number, not {pts!r}")
                    pts = 0
                if name in names:
                    err(f"{at}: two items of the section have this name")
                names.add(name)
                for k in set(i) - ITEM_KEYS:
                    warn(f"{at}: unknown field {k!r} is ignored")
                desc = desc if isinstance(desc, str) else ""
                for text in (desc, str(name)):
                    if re.search(r"[\x00-\x08\x09\x0b-\x1f]", text):
                        err(f"{at}: a LaTeX backslash was lost (\"\\t\" in \"\\tau\" became a tab, say); write it twice inside double quotes")
                        break
                if i.get("is_extra_credit"):
                    extra += pts
                else:
                    points += pts
                good_faith = "good faith" in f"{name} {desc}".lower()
                faith += pts if good_faith and not i.get("is_extra_credit") else 0
                if good_faith:
                    continue
                values = [v for v in _values(desc) if len(v.replace(".", "").lstrip("0")) >= 3]
                if (values or (figure and _values(desc))) and not TOLERANCE.search(desc):
                    warn(f"{at}: gives a value but no tolerance (\"within 5 percent\", \"61 (60 to 62)\")")
                if known and not figure:
                    lost = [v for v in values if not _in_solution(v, known)]
                    if lost:
                        warn(f"{at}: {', '.join(lost)} not found in the solution to {label}; check it")
                if VAGUE.search(desc) and not values:
                    warn(f"{at}: \"{VAGUE.search(desc).group(0)}\" gives the grader nothing to check; say what a correct one shows")
                if len(desc.split()) > 90:
                    warn(f"{at}: {len(desc.split())} words; split it if it checks more than one thing")
            if not figure and points and not faith:
                warn(f"{where}: no good-faith item, so a wrong attempt can score 0 and then cannot be made up in corrections")
            out.parts.append({"title": title, "points": points, "extra": extra, "good_faith": faith, "items": len(items), "figure": figure})
            if figure:
                fig = s["figure"] if isinstance(s["figure"], dict) else {}
                for k in set(fig) - FIGURE_KEYS:
                    warn(f"{where}: unknown figure field {k!r} is ignored")
                if not fig.get("asked"):
                    warn(f"{where}: `asked` is missing; say in a sentence what the student was asked to draw")
                refs = reference_names(s)
                if not refs:
                    warn(f"{where}: no reference figure; grading is more reliable with one")
                found = {}
                for r in refs:
                    path = next((d / r for d in dirs if (d / r).exists()), None)
                    if path is None and dirs:
                        err(f"{where}: reference figure {r} not found in {', '.join(map(str, dirs))}")
                    elif path:
                        found[r] = path
                if points and not any(re.search(r"attached|included|present", f"{i.get('name')} {i.get('description')}", re.IGNORECASE) for i in items):
                    warn(f"{where}: no \"Plot attached\" item to separate a missing plot from a wrong one")
                if points and part and not related_parts(part, [w for w in written if w]):
                    warn(f"{where}: has no written section for the same part, so a missing plot cannot be made up in corrections")
                out.figures.append({"title": title, "asked": fig.get("asked", ""), "references": found, "items": items})
    return out


STYLE = """body{font:16px/1.5 system-ui,sans-serif;max-width:1300px;margin:0 auto;padding:20px;color:#1d2430;background:#fff}
section{border-top:1px solid #d5dae2;padding:20px 0;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:28px}
h2{grid-column:1/-1;margin:0;font-size:20px}img{max-width:100%;border:1px solid #d5dae2}li{margin:0 0 14px}.p{color:#5b6675}
@media(max-width:800px){section{grid-template-columns:1fr}}"""


def write_page(report: Report, path: Path) -> Path:
    """The reference figures beside the wording of their items, for the instructor to read."""
    from lata.figures import render_file
    parts = []
    for f in report.figures:
        pics = "".join(f'<img alt="{escape(n)}" src="data:image/png;base64,{base64.b64encode(render_file(p)).decode()}"><p class="p">{escape(n)}</p>'
                       for n, p in f["references"].items()) or "<p>No reference figure.</p>"
        items = "".join(f'<li><b>{escape(str(i.get("name")))}</b> <span class="p">({i.get("points")} pt{", extra credit" if i.get("is_extra_credit") else ""})</span>'
                        f'<br>{escape(str(i.get("description")))}</li>' for i in f["items"])
        parts.append(f'<section><h2>{escape(str(f["title"]))}</h2><div>{pics}</div><div><p class="p">Asked: {escape(str(f["asked"]))}</p><ol>{items}</ol></div></section>')
    path.write_text(f'<!doctype html><meta charset="utf-8"><title>Figure items to review</title><style>{STYLE}</style><h1>Figure items to review</h1>'
                    '<p>LaTA accepts any figure that fits these words, even if it differs from the reference. For each item, ask: '
                    '<b>could a wrong plot still fit it? Could a correct plot fail it?</b></p>' + "".join(parts))
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Check a rubric before grading with it")
    ap.add_argument("rubric", type=Path)
    ap.add_argument("--solution", type=Path, help="the reference solution .tex; labels, values and figures are checked against it")
    ap.add_argument("--figures-dir", type=Path, action="append", default=[], help="where reference figures are, if not in the solution's folder (data/solutions/HW1/ for HW1.tex) or beside it")
    ap.add_argument("--total", type=float, help="the points the rubric should add up to (extra credit excluded)")
    a = ap.parse_args(argv)
    for p in (a.rubric, a.solution):
        if p and not p.exists():
            print(f"❌ {p} does not exist")
            return 1
    r = check(a.rubric, a.solution, a.figures_dir)
    total = sum(p["points"] for p in r.parts)
    if a.total is not None and r.parts and abs(total - a.total) > 1e-9:
        r.errors.append(f"adds up to {total:g} points, not {a.total:g}")
    if r.parts:
        width = max(len(str(p["title"])) for p in r.parts)
        print(f"{'':{width}}  points  good faith  items")
        for p in r.parts:
            print(f"{str(p['title']):{width}}  {p['points']:6g}  {p['good_faith'] or '-':>10}  {p['items']:5}"
                  + (f"  +{p['extra']:g} extra credit" if p["extra"] else "") + ("  (from the figure)" if p["figure"] else ""))
        faith = sum(p["good_faith"] for p in r.parts)
        figs = sum(p["points"] for p in r.parts if p["figure"])
        print(f"{'Total':{width}}  {total:6g}  {faith:10g}  {sum(p['items'] for p in r.parts):5}"
              + (f"   ({faith / total:.0%} good faith" + (f"; {total - figs:g} from the LaTeX and {figs:g} from figures, which count only with figures.mode: grade" if figs else "") + ")" if total else ""))
    for e in r.errors:
        print(f"❌ {e}")
    for w in r.warnings:
        print(f"⚠️  {w}")
    if r.figures and not any("not found" in e for e in r.errors):
        page = write_page(r, a.rubric.with_name(a.rubric.stem + "_figures.html"))
        print(f"👀 The instructor should read the wording of {sum(len(f['items']) for f in r.figures)} figure item(s): {page}")
    print("❌ Fix the errors before grading." if r.errors else "✅ No errors." + (" Look over the warnings." if r.warnings else ""))
    return 1 if r.errors else 0


if __name__ == "__main__":
    sys.exit(main())
