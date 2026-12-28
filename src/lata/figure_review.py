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
figures_review.html: every figure LaTA graded for an assignment, beside what it decided.

One local page in the output folder, rebuilt after each run from the records in debug/, for
looking over the figure grades: in shadow mode to compare with your own grading, in grade
mode to check the held reports. Students whose figures raised a doubt come first. The page
holds student work: it stays in data/output like the reports.
"""

import json
from html import escape
from pathlib import Path
from urllib.parse import quote

from lata import figures
from lata.injection import FIGURE_RESULT
from lata.rubric import figure_rubric, reference_dirs, reference_names, rubric_path

REVIEW_FILE = "figures_review.html"

STYLE = """
body{font:15px/1.45 system-ui,sans-serif;margin:0 auto;max-width:1500px;padding:20px;color:#1d2430;background:#fff}
h2{margin:36px 0 6px;font-size:18px;border-top:1px solid #d5dae2;padding-top:18px} h3{margin:14px 0 6px;font-size:15px}
.row{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:20px} .figs{display:flex;flex-wrap:wrap;gap:10px;align-content:flex-start}
figure{margin:0;border:1px solid #d5dae2;padding:4px;max-width:420px} img{max-width:100%;display:block} figcaption{font-size:12px;color:#5b6675}
table{border-collapse:collapse;width:100%} td{border-bottom:1px solid #e6e9ee;padding:5px 6px;vertical-align:top}
.no{color:#a3202b;font-weight:600}.yes{color:#1c6b3a}.note{background:#fff4d6;padding:5px 8px;margin:6px 0}.obs{color:#5b6675;font-size:13px}
.ref{background:#f4f6f9;padding:10px} label{margin-right:16px} .warn{background:#fde3e3;padding:5px 8px;margin:6px 0}
"""
SCRIPT = """
function f(){const d=document.getElementById('d').checked,l=document.getElementById('l').checked;
document.querySelectorAll('section').forEach(s=>{s.style.display=((!d||s.dataset.doubt=='1')&&(!l||s.dataset.lost=='1'))?'':'none'})}
"""


def _figure(src: str, caption: str) -> str:
    src = quote(src)
    return (f'<figure><a href="{escape(src)}"><img loading="lazy" src="{escape(src)}" alt="{escape(caption)}"></a>'
            f'<figcaption>{escape(caption)}</figcaption></figure>')


def _references(output_dir: Path, config: dict) -> str:
    """The reference figures, rendered once into figures_reference/."""
    import yaml
    rubric = figure_rubric(yaml.safe_load(rubric_path(config).read_text()) or {})
    names = list(dict.fromkeys(n for secs in rubric.values() for s in secs for n in reference_names(s)))
    out = []
    for name in names:
        path = next((d / name for d in reference_dirs(config) if (d / name).exists()), None)
        if path is None:
            continue
        png = output_dir / "figures_reference" / f"{Path(name).stem}.png"
        if not png.exists() or png.stat().st_mtime < path.stat().st_mtime:
            png.parent.mkdir(parents=True, exist_ok=True)
            png.write_bytes(figures.render_file(path))
        out.append(_figure(f"figures_reference/{png.name}", name))
    return f'<h3>Reference figures</h3><div class="figs ref">{"".join(out)}</div>' if out else ""


def _record(path: Path, output_dir: Path) -> tuple:
    r = json.loads(path.read_text())
    v, folder = r["verdict"], path.parent.relative_to(output_dir)
    doubts, evidence = v["review"], v["evidence"]
    pages = sorted({-n for s in v["sections"] for n in s["images"] if n < 0})
    pics = [_figure(f"{folder}/image_{n}.png", f"image {n}, page {m['page']}") for n, m in enumerate(v["images"], 1)]
    pics += [_figure(f"{folder}/page_{p}.png", f"page {p}, found on the second look") for p in pages]
    items = iter(r["items"])
    rows = []
    for s in v["sections"]:
        used = ", ".join(f"image {n}" if n > 0 else f"page {-n}" for n in s["images"]) or "no figure found"
        rows.append(f'<tr><td colspan="3"><b>{escape(s["title"])}</b> <span class="obs">({used})</span></td></tr>')
        for i in s["items"]:
            g = next(items)
            mark = '<td class="yes">met</td>' if i["met"] else '<td class="no">not met</td>'
            rows.append(f'<tr>{mark}<td>{g["score"]:g}/{g["max_score"]:g}</td><td>{escape(i["name"])}'
                        f'{" <b>(unsure)</b>" if i["unsure"] else ""}<div class="obs">{escape(i["observed"])}</div></td></tr>')
    got = sum(i["score"] for i in r["items"])
    lost = any(i["score"] < i["max_score"] and not i["is_extra_credit"] for i in r["items"])
    notes = "".join(f'<div class="note">{escape(d)}</div>' for d in doubts) + \
            "".join(f'<div class="warn">Possible prompt injection: {escape(e)}</div>' for e in evidence)
    html = (f'<section data-doubt="{int(bool(doubts or evidence))}" data-lost="{int(lost)}">'
            f'<h2>{escape(r["student"])} &middot; {escape(r["label"])} &middot; {got:g} pts</h2>{notes}'
            f'<div class="row"><div class="figs">{"".join(pics) or "No figures found."}</div><table>{"".join(rows)}</table></div></section>')
    return (not (doubts or evidence), not lost, r["student"], r["label"]), html, bool(doubts or evidence), lost


def write_review(output_dir: Path, config: dict) -> Path:
    output_dir = Path(output_dir)
    records = []
    for path in sorted((output_dir / "debug").glob(f"*/*/{FIGURE_RESULT}")):
        try:
            records.append(_record(path, output_dir))
        except (OSError, ValueError, KeyError, StopIteration) as e:
            print(f"   ⚠️  Figure record {path} could not be shown: {e}")
    records.sort(key=lambda r: r[0])
    name = config["grading"].get("assignment_name", "")
    page = output_dir / REVIEW_FILE
    page.write_text(
        f'<!doctype html><meta charset="utf-8"><title>{escape(name)} figures</title><style>{STYLE}</style>'
        f'<h1>{escape(name)}: figures</h1><p>{len(records)} problem(s) graded from figures; '
        f'{sum(r[2] for r in records)} with something to check; {sum(r[3] for r in records)} with points off.</p>'
        '<p><label><input type="checkbox" id="d" onchange="f()"> only ones to check</label>'
        '<label><input type="checkbox" id="l" onchange="f()"> only ones with points off</label></p>'
        + _references(output_dir, config) + "".join(r[1] for r in records) + f"<script>{SCRIPT}</script>")
    return page
