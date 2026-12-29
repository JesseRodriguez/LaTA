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
Rubric files: which sections are graded from the LaTeX and which from figures.

A section with a `figure:` entry asks for a plot or sketch and is graded from the images in
the student's PDF (figure_grader.py). What that does to the report is grading.figures.mode:

    off      figure sections are ignored; plots are graded by hand
    shadow   figures are graded, but only for the instructor: results go to
             figures_review.html, never into a report or a grade (the default)
    grade    figure sections count, like any other section

So that every total agrees (reports, Gradescope entry, setup, the audit), everything that
needs "the rubric LaTA grades" gets it from graded_rubric().
"""

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml

MODES = ("off", "shadow", "grade")
HOLDS = ("doubts", "deductions", "none")      # see pipeline.holds


def is_figure_section(section: dict) -> bool:
    return bool(section.get("figure"))


def part_id(title: str) -> Tuple[Optional[str], str]:
    """(the part of the assignment a section title names, the rest of the title):
    "Problem 1 (a)" -> "1a", "Problem 3" -> "3", "Problem 2 (a)(ii) plot" -> ("2a(ii)", "plot").
    None for a title that does not start with "Problem N"."""
    m = re.match(r"Problem\s+(\d+)\s*(?:\(([a-z])\))?\s*(?:\(([ivx]+|\d+)\))?", title or "", re.IGNORECASE)
    if not m:
        return None, (title or "").strip()
    number, letter, sub = m.groups()
    return number + (letter or "").lower() + (f"({sub.lower()})" if sub else ""), title[m.end():].strip()


def related_parts(part: str, others) -> List[str]:
    """The ids among `others` that the work for `part` belongs to: the part itself or its
    sub-parts, else the closest part or problem containing it."""
    number, letter, sub = re.fullmatch(r"(\d+)([a-z]?)(\(.+\))?", part).groups()
    for scope in dict.fromkeys((part, number + letter)):
        found = [o for o in others if o == scope or (scope != number and o.startswith(scope + "("))
                 or (part == number and re.match(r"\d+", o).group(0) == number)]
        if found:
            return found
    return [o for o in others if o == number]


def split_sections(sections: List[dict]) -> Tuple[List[dict], List[dict]]:
    """(sections graded from the LaTeX, sections graded from figures)."""
    return ([s for s in sections if not is_figure_section(s)],
            [s for s in sections if is_figure_section(s)])


def figure_settings(config: dict) -> dict:
    s = {"mode": "shadow", "hold": "doubts", **((config.get("grading") or {}).get("figures") or {})}
    if s["mode"] is False:            # YAML reads a bare `off` as false
        s["mode"] = "off"
    if s["mode"] not in MODES:
        raise ValueError(f"grading.figures.mode is {s['mode']!r}; use one of {', '.join(MODES)}")
    if s["hold"] is None or s["hold"] is False:
        s["hold"] = "none"
    if s["hold"] not in HOLDS:
        raise ValueError(f"grading.figures.hold is {s['hold']!r}; use one of {', '.join(HOLDS)}")
    return s


def rubric_path(config: dict) -> Path:
    return Path(config["paths"].get("rubrics_dir", "data/rubrics")) / config["paths"]["rubric_file"]


def figure_rubric(rubric: dict) -> Dict[str, List[dict]]:
    """{problem: its figure sections}, problems without any left out."""
    out = {label: split_sections(sections or [])[1] for label, sections in (rubric or {}).items()}
    return {label: s for label, s in out.items() if s}


def graded_rubric(rubric: dict, config: Optional[dict] = None) -> dict:
    """The part of the rubric that counts toward the report."""
    if figure_settings(config or {})["mode"] == "grade":
        return rubric or {}
    out = {label: split_sections(sections or [])[0] for label, sections in (rubric or {}).items()}
    return {label: s for label, s in out.items() if s or not (rubric.get(label))}


def total_points(rubric: dict) -> float:
    """Points a rubric is out of, extra credit excluded, as in the reports."""
    return float(sum(i.get("points", 0) for sections in rubric.values() for s in sections or []
                     for i in s.get("items", []) if not i.get("is_extra_credit", False)))


def uses_figures(config: dict) -> bool:
    """Whether grading this assignment needs the students' PDFs."""
    if figure_settings(config)["mode"] == "off":
        return False
    try:
        return bool(figure_rubric(yaml.safe_load(rubric_path(config).read_text()) or {}))
    except (OSError, KeyError, yaml.YAMLError):
        return False


def figure_titles(config: dict) -> set:
    """Titles of the sections graded from figures."""
    try:
        rubric = yaml.safe_load(rubric_path(config).read_text()) or {}
    except (OSError, KeyError, yaml.YAMLError):
        return set()
    return {s.get("title") for secs in figure_rubric(rubric).values() for s in secs}


def solution_figures_dir(solution_file) -> Path:
    """The folder of a solution's reference figures: the one named after it
    (data/solutions/HW1.tex -> data/solutions/HW1/), else the folder the solution is in.
    When the named folder exists it is the only one: falling back to a folder shared by all
    homeworks could pick up another homework's p1a.png without anyone noticing."""
    solution = Path(solution_file)
    own = solution.with_suffix("")
    return own if own.is_dir() else solution.parent


def reference_dirs(config: dict) -> List[Path]:
    """Where reference figures are looked for: paths.figures_dir, then the solution's folder."""
    paths = config.get("paths") or {}
    dirs = [Path(paths["figures_dir"])] if paths.get("figures_dir") else []
    if paths.get("solution_file"):
        dirs.append(solution_figures_dir(paths["solution_file"]))
    return dirs


def reference_names(section: dict) -> List[str]:
    fig = section.get("figure")
    names = fig.get("reference") if isinstance(fig, dict) else None
    return [names] if isinstance(names, str) else list(names or [])


def missing_references(config: dict) -> List[str]:
    """Reference figures the rubric names that cannot be found."""
    if not uses_figures(config):
        return []
    rubric = yaml.safe_load(rubric_path(config).read_text()) or {}
    dirs = reference_dirs(config)
    names = dict.fromkeys(n for secs in figure_rubric(rubric).values() for s in secs for n in reference_names(s))
    return [n for n in names if not any((d / n).exists() for d in dirs)]
