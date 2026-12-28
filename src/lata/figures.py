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
Finding a student's figures in their PDF.

LaTA grades the .tex, but plots and sketches only exist in the PDF. This module locates
the figures drawn on each page (plots included as vector or raster images, TikZ drawings,
scanned sketches), works out which problem each belongs to, and renders them as images for
the grading model (see figure_grader.py).

Which problem a figure belongs to comes from the "Problem N" headings in the PDF's text.
When a PDF has none (a scan, or a student who removed them), the order of the
\\includegraphics commands in the .tex decides, if it accounts for every figure found;
otherwise every figure is a candidate for every problem and the model picks. A student's
missing plot is never concluded from this module alone: when no figure answers a rubric
section, the grader looks again at whole pages.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

MIN_SIDE = 55.0            # points; smaller drawings are matrix brackets, boxes, rules
MERGE_GAP = 10.0           # drawings closer than this are one figure (subplots, side-by-side)
MAX_FIGURES = 10           # per problem; the largest are kept, in reading order
FIGURE_PIXELS = 1.3e6      # pixels in a rendered figure (about 1,300 vision tokens)
PAGE_PIXELS = 2.2e6        # pixels in a rendered page
MAX_DPI = 220

_HEADING = re.compile(r"^\s*(?:Problem|Prob\.?|Question)\s*#?\s*(\d{1,2})\b", re.IGNORECASE)
_CAPTION = re.compile(r"^\s*(?:Figure|Fig\.?)\s*\d+", re.IGNORECASE)
_COMMENT = re.compile(r"(?<!\\)%.*")
_GRAPHIC = re.compile(r"\\includegraphics\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}|\\includepdf\b"
                      r"|\\begin\{tikzpicture\}|\\begin\{overpic\}")


@dataclass
class Figure:
    page: int                                      # 0-based
    bbox: Tuple[float, float, float, float]        # points, caption included
    caption: str = ""
    text: str = ""                                 # the PDF's own text inside it (axis labels...)
    problem: Optional[int] = None

    @property
    def area(self) -> float:
        return (self.bbox[2] - self.bbox[0]) * (self.bbox[3] - self.bbox[1])


@dataclass
class Located:
    """The figures that may answer one problem, and how they were matched to it."""
    figures: List[Figure]
    pages: List[int]                               # the pages this problem spans
    how: str                                       # headings | headings, floats | elsewhere | tex-order | all
    total: int = 0                                 # figures in the whole document
    dropped: int = 0                               # beyond MAX_FIGURES
    elsewhere: List[int] = field(default_factory=list)   # pages with figures outside `pages`


def open_pdf(path):
    import pymupdf
    doc = pymupdf.open(str(path))
    if doc.needs_pass:
        raise ValueError("the PDF is password-protected")
    if not doc.is_pdf:
        raise ValueError("not a PDF")
    return doc


def _union(a, b):
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def _near(a, b, gap) -> bool:
    return a[0] - gap <= b[2] and b[0] - gap <= a[2] and a[1] - gap <= b[3] and b[1] - gap <= a[3]


def _merge(rects: List[tuple], gap: float) -> List[tuple]:
    rects, changed = list(rects), True
    while changed:
        changed, out = False, []
        for r in rects:
            for i, o in enumerate(out):
                if _near(r, o, gap):
                    out[i] = _union(r, o)
                    changed = True
                    break
            else:
                out.append(r)
        rects = out
    return rects


def _is_rule(d: dict) -> bool:
    """A black or gray thin horizontal/vertical line (or an empty box): table and frame parts."""
    color = d.get("color") or d.get("fill") or (0, 0, 0)
    if max(color) - min(color) > 0.05:
        return False
    if d.get("fill") and min(d["rect"][2] - d["rect"][0], d["rect"][3] - d["rect"][1]) > 2.5 and min(d["fill"]) < 0.97:
        return False                                           # a filled shape
    for item in d["items"]:
        if item[0] == "l":
            a, b = item[1], item[2]
            if abs(a.x - b.x) > 0.5 and abs(a.y - b.y) > 0.5:
                return False                                   # a slanted line: a curve
        elif item[0] != "re":
            return False                                       # Bezier or quad
    return True


def _only_rules(rect, drawings) -> bool:
    mine = [d for d in drawings if _near(rect, tuple(d["rect"]), 0)]
    return bool(mine) and len(mine) < 200 and all(_is_rule(d) for d in mine)


def find_figures(doc) -> List[Figure]:
    """Every figure-sized drawing or image in the document, in reading order."""
    figures = []
    for number, page in enumerate(doc):
        bounds = page.rect
        rects = [tuple(info["bbox"]) for info in page.get_image_info()]
        try:
            drawings = page.get_drawings()
            # tables and boxed equations are drawn too, but only as straight rules
            rects += [tuple(r) for r in page.cluster_drawings(drawings=drawings, x_tolerance=6, y_tolerance=6)
                      if not _only_rules(tuple(r), drawings)]
        except Exception:                          # malformed page content: images only
            pass
        clipped = []
        for r in rects:
            r = (max(r[0], bounds.x0), max(r[1], bounds.y0), min(r[2], bounds.x1), min(r[3], bounds.y1))
            if r[2] - r[0] >= 15 and r[3] - r[1] >= 15:
                clipped.append(r)
        blocks = [b for b in page.get_text("blocks") if b[6] == 0]
        for r in _merge(clipped, MERGE_GAP):
            if r[2] - r[0] < MIN_SIDE or r[3] - r[1] < MIN_SIDE:
                continue
            inside = " ".join(b[4].strip() for b in blocks if _near(r, b[:4], 0))
            caption = ""
            for b in blocks:
                if _CAPTION.match(b[4]) and b[0] < r[2] and b[2] > r[0] and -5 <= b[1] - r[3] <= 45:
                    caption = " ".join(b[4].split())
                    r = _union(r, b[:4])
                    break
            pad = 8.0
            r = (max(r[0] - pad, bounds.x0), max(r[1] - pad, bounds.y0),
                 min(r[2] + pad, bounds.x1), min(r[3] + pad, bounds.y1))
            figures.append(Figure(page=number, bbox=r, caption=caption[:300], text=inside[:2000]))
    figures.sort(key=lambda f: (f.page, round(f.bbox[1] / 20), f.bbox[0]))
    return figures


def headings(doc) -> Dict[int, Tuple[int, float]]:
    """{problem number: (page, y)} of each "Problem N" heading, in increasing order."""
    found = []
    for number, page in enumerate(doc):
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                text = "".join(s["text"] for s in line["spans"])
                m = _HEADING.match(text)
                if m and len(text.strip()) <= 40:          # a heading, not a sentence
                    found.append((int(m.group(1)), number, line["bbox"][1]))
    out: Dict[int, Tuple[int, float]] = {}
    last = 0
    for n, page, y in found:                               # first of each number, in order
        if n > last and n not in out:
            out[n] = (page, y)
            last = n
    return out


def tex_figures(tex_chunk: str) -> int:
    """How many figures a problem's LaTeX draws (comments ignored)."""
    text = "\n".join(_COMMENT.sub("", ln) for ln in (tex_chunk or "").splitlines())
    return len(_GRAPHIC.findall(text))


def locate(doc, number: int, tex_chunks: Optional[Dict[int, str]] = None,
           figures: Optional[List[Figure]] = None) -> Located:
    """The figures belonging to problem `number`."""
    figures = find_figures(doc) if figures is None else figures
    heads = headings(doc)
    everything = list(range(len(doc)))
    counts = {n: tex_figures(t) for n, t in (tex_chunks or {}).items()}
    if number in heads:
        start = heads[number]
        later = [pos for n, pos in heads.items() if n > number]
        end = min(later) if later else (len(doc), 0.0)
        mine = [f for f in figures if start <= (f.page, (f.bbox[1] + f.bbox[3]) / 2) < end]
        last = end[0] if end[1] > 90 else end[0] - 1       # next heading at the top of a page: not ours
        pages, how = [p for p in everything if start[0] <= p <= last], "headings"
        # LaTeX lets figures float past the next problem's heading. If the .tex draws more
        # than were found here, the ones that follow are candidates too.
        short = counts.get(number, 0) - len(mine)
        if short > 0:
            after = [f for f in figures if (f.page, (f.bbox[1] + f.bbox[3]) / 2) >= end][:short]
            if after:
                mine, how = mine + after, "headings, floats"
                pages = sorted({*pages, *(f.page for f in after)})
        if not mine and figures:                          # plots collected at the end, say
            mine, how = figures, "elsewhere"
    else:
        mine, pages, how = figures, everything, "all"
        if counts and number in counts and sum(counts.values()) == len(figures):
            before = sum(c for n, c in counts.items() if n < number)
            mine, how = figures[before:before + counts[number]], "tex-order"
            pages = sorted({f.page for f in mine}) or everything
    kept = sorted(mine, key=lambda f: -f.area)[:MAX_FIGURES]
    kept = [f for f in mine if f in kept]
    return Located(figures=kept, pages=pages, how=how, total=len(figures), dropped=len(mine) - len(kept),
                   elsewhere=sorted({f.page for f in figures} - set(pages)))


def _png(page, clip, pixels: float) -> bytes:
    import pymupdf
    rect = pymupdf.Rect(clip) if clip is not None else page.rect
    zoom = min((pixels / max(rect.width * rect.height, 1)) ** 0.5, MAX_DPI / 72)
    return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=rect, alpha=False).tobytes("png")


def render_figure(doc, fig: Figure, pixels: float = FIGURE_PIXELS) -> bytes:
    return _png(doc[fig.page], fig.bbox, pixels)


def render_page(doc, number: int, pixels: float = PAGE_PIXELS) -> bytes:
    return _png(doc[number], None, pixels)


def render_file(path: Path, pixels: float = FIGURE_PIXELS) -> bytes:
    """A reference figure given as its own file (.pdf, .png, .jpg...), as PNG."""
    import pymupdf
    with pymupdf.open(str(path)) as doc:
        # a small image file is enlarged to the same size a student's figure would have
        page = doc[0]
        zoom = (pixels / max(page.rect.width * page.rect.height, 1)) ** 0.5
        return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).tobytes("png")
