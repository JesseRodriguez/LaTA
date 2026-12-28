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
Looks over the computer and the LaTA setup, and says what is missing and how to fix it:

    uv run python -m lata.doctor            # --json for programs, --config FILE

It only looks: nothing is installed, downloaded, changed or graded, and no student file is
opened. Exits with 1 while something needed is missing.
"""

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List, Optional

import yaml

from lata import models
from lata.rubric import figure_settings
from lata.serving import DEFAULT_MODEL_DIRS, find_llama_server, gguf_candidates, ollama_candidates, resolve_model, sees_images

MARK = {"ok": "✅", "missing": "❌", "warning": "⚠️ ", "todo": "⬜"}      # todo: a later step, not a fault


@dataclass
class Check:
    area: str
    status: str
    message: str
    fix: str = ""


def _run(*cmd, timeout=20) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (r.stdout + r.stderr).strip() if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def hardware() -> dict:
    """The machine, and `gpu_gb`: the memory a model can use (None if it cannot be told)."""
    system, machine = platform.system(), platform.machine()
    info = {"os": f"{system} {platform.release()}", "machine": machine, "chip": "", "memory_gb": None, "gpu": "", "gpu_gb": None}
    if system == "Darwin":
        info["os"] = f"macOS {platform.mac_ver()[0]}"
        info["chip"] = _run("sysctl", "-n", "machdep.cpu.brand_string")
        info["memory_gb"] = round(int(_run("sysctl", "-n", "hw.memsize") or 0) / 2**30)
        if machine == "arm64":
            # macOS lets the GPU use about two thirds to three quarters of the memory
            limit = int(_run("sysctl", "-n", "iogpu.wired_limit_mb") or 0)
            total = info["memory_gb"] * 2**30 / 1e9
            info["gpu"] = "Apple GPU (shares the computer's memory)"
            info["gpu_gb"] = round(limit * 2**20 / 1e9 if limit else total * (0.75 if info["memory_gb"] > 36 else 0.67), 1)
        return info
    try:
        info["memory_gb"] = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30)
        info["chip"] = next(iter(re.findall(r"model name\s*:\s*(.*)", Path("/proc/cpuinfo").read_text())), "")
    except (OSError, ValueError, AttributeError):
        info["chip"] = platform.processor()
    cards = [l.rsplit(",", 1) for l in _run("nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits").splitlines() if "," in l]
    cards = [(n.strip(), float(m)) for n, m in cards if re.fullmatch(r"\s*[\d.]+\s*", m)]
    if cards:
        info["gpu"] = ", ".join(n for n, _ in cards)
        info["gpu_gb"] = round(sum(m for _, m in cards) * 2**20 / 1e9 * 0.95, 1)
    return info


def check_latex(template: Path = Path("templates/feedback_report.tex")) -> Check:
    how = {"Darwin": "brew install --cask mactex-no-gui   (about 6 GB; asks for the Mac's password, so run it in your own terminal)",
           "Linux": "sudo apt-get install texlive-latex-extra texlive-fonts-recommended   (or your distribution's TeX Live)"
           }.get(platform.system(), "install TeX Live (tug.org/texlive) or MiKTeX")
    if not shutil.which("pdflatex"):
        extra = "; if it is installed already, open a new terminal so that it is on the PATH" if platform.system() == "Darwin" else ""
        return Check("LaTeX", "missing", "pdflatex not found: feedback reports are made with it", how + extra)
    lines = re.findall(r"^\\usepackage.*$", template.read_text(), re.M) if template.exists() else []
    names = [n.strip() for l in lines for n in re.search(r"\{(.*?)\}", l).group(1).split(",")]
    lost = [n for n in names if shutil.which("kpsewhich") and not _run("kpsewhich", f"{n}.sty")]
    if lost:
        return Check("LaTeX", "missing", f"LaTeX packages missing: {', '.join(lost)}",
                     f"sudo tlmgr install {' '.join(lost)}   (or your distribution's package with them)")
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "t.tex").write_text("\n".join([r"\documentclass{article}", *lines, r"\begin{document}$x^2$\end{document}"]))
        _run("pdflatex", "-interaction=nonstopmode", "-halt-on-error", "-output-directory", d, str(Path(d) / "t.tex"), timeout=120)
        if not (Path(d) / "t.pdf").exists():
            log = Path(d) / "t.log"
            error = next((l for l in log.read_text(errors="replace").splitlines() if l.startswith("!")), "") if log.exists() else ""
            return Check("LaTeX", "missing", f"pdflatex could not make a test page {error}".strip(), how)
    return Check("LaTeX", "ok", "pdflatex works, with the packages the reports need")


def _paths(config: dict):
    for a in config.get("assignments") or [{}]:
        yield (a.get("name"), {**(config.get("paths") or {}), **(a.get("paths") or {}),
                               **{k: a[k] for k in ("rubric_file", "solution_file") if a.get(k)}}, a.get("grading") or {})


def points(report, config: dict) -> str:
    """The rubric's points, and whether its plots count."""
    plots = sum(p["points"] for p in report.parts if p["figure"])
    written = sum(p["points"] for p in report.parts) - plots
    mode = figure_settings(config)["mode"]
    if not plots or mode == "grade":
        return f"{written + plots:g} points" + (f", {plots:g} of them for plots" if plots else "")
    return f"{written:g} points; {plots:g} more for plots do not count (figures.mode: {mode}), so they belong in points_awarded_elsewhere"


def check_config(path: Path, config: Optional[dict], error: str) -> List[Check]:
    if error:
        return [Check("Config", "missing", f"{path} is not valid YAML: {error}")]
    if config is None:
        return [Check("Config", "todo", f"{path} does not exist yet", "cp config.example.yaml config.yaml, then fill it in")]
    out = [Check("Config", "ok", f"{path} read")]
    for name, p, grading in _paths(config):
        rubric = Path(p.get("rubrics_dir") or "data/rubrics") / str(p.get("rubric_file"))
        solution = Path(str(p.get("solution_file")))
        lost = [str(f) for f in (rubric, solution) if not f.is_file()]
        if lost:
            out.append(Check("Assignment", "todo", f"{name or 'the assignment in the config'}: not there yet: {', '.join(lost)}",
                             "docs/agents/RUBRICS.md"))
            continue
        from lata.check_rubric import check
        figures = [Path(p["figures_dir"])] if p.get("figures_dir") else []
        r = check(rubric, solution, figures)
        how = f"uv run python -m lata.check_rubric {rubric} --solution {solution}"
        out.append(Check("Assignment", "missing", f"{name or rubric.name}: {len(r.errors)} error(s) in the rubric: {r.errors[0]}", how) if r.errors
                   else Check("Assignment", "ok", f"{name or rubric.name}: rubric fits the solution, {points(r, {**config, 'grading': {**(config.get('grading') or {}), **grading}})}"))
    email = config.get("email") or {}
    if email.get("backend", "smtp") == "smtp" and not email.get("smtp_server"):
        out.append(Check("Email", "todo", "no way to send email set up yet", "docs/email/EMAIL_QUICK_START.md"))
    elif email.get("backend") == "applescript" and platform.system() != "Darwin":
        out.append(Check("Email", "missing", "the applescript backend needs a Mac", "use smtp: docs/email/EMAIL_QUICK_START.md"))
    else:
        out.append(Check("Email", "ok", f"set to {'Mail.app' if email.get('backend') == 'applescript' else email['smtp_server']} (not tried)",
                         "test: uv run python -m lata.email_check --to YOUR_ADDRESS"))
    return out


def check_models(config: dict, hw: dict) -> List[Check]:
    system = config.get("system") or {}
    grader = system.get("grader") or {}
    host = system.get("ollama_host") or "http://localhost:11434/v1"
    dirs = system.get("model_dirs") or DEFAULT_MODEL_DIRS
    out, server = [], ""
    try:
        server = find_llama_server(system.get("llama_server"))
        version = re.search(r"version: (.*)", _run(server, "--version"))
        out.append(Check("Model server", "ok", f"llama-server {version.group(1) if version else ''} ({server})"))
    except RuntimeError:
        pass
    ollama = ollama_candidates(host)
    if ollama or (shutil.which("ollama") and not server):
        out.append(Check("Model server", "ok", f"Ollama, {len(ollama)} model(s)" if ollama else "Ollama is installed; it has no models, or is not running"))
    if not out:
        out.append(Check("Model server", "missing", "no model server (llama.cpp, or Ollama)", {
            "Darwin": "brew install llama.cpp", "Windows": "winget install llama.cpp"}.get(
            platform.system(), "conda install -c conda-forge llama.cpp   (has CUDA builds), or brew install llama.cpp")))
    if grader.get("base_url") and grader.get("model_name"):
        out.append(Check("Grading model", "ok", f"{grader['model_name']} at {grader['base_url']} (not contacted)"))
        return out
    if not grader.get("model"):
        name = grader.get("model_name")
        if name and any(c.name == name for c in ollama):
            out.append(Check("Grading model", "ok", f"{name} (Ollama)"))
        else:
            here = [c.describe() for c in ollama + gguf_candidates(dirs)]
            out.append(Check("Grading model", "todo", "no grading model chosen yet" + (f"; on this computer: {'; '.join(here)}" if here else
                             f"; none found in Ollama or {', '.join(map(str, dirs))}"), "set system.grader.model in the config; suggestions below"))
        return out
    try:
        found = resolve_model(grader["model"], host, dirs)
    except RuntimeError as e:
        installed = ollama + gguf_candidates(dirs)
        out.append(Check("Grading model", "missing", " ".join(str(e).split()) if installed else f"{grader['model']!r} is not downloaded",
                         "suggestions below"))
        return out
    if found.kind == "gguf" and not server:
        out.append(Check("Grading model", "missing", f"{found.name} needs llama-server", "install llama.cpp"))
        return out
    slots = int((config.get("grading") or {}).get("concurrency") or 1)
    need = found.size_gb + models.GB_OVERHEAD + slots * models.GB_PER_SLOT
    if hw["gpu_gb"] and need > hw["gpu_gb"]:
        out.append(Check("Grading model", "warning", f"{found.name} with {slots} slot(s) needs about {need:.0f} GB; the GPU can use about {hw['gpu_gb']:.0f} GB",
                         "lower grading.concurrency, or a smaller model"))
    else:
        out.append(Check("Grading model", "ok", found.describe()))
    if sees_images(config) is False:
        out.append(Check("Grading model", "warning", "it cannot see images, so it cannot grade plots",
                         "put its mmproj file beside the GGUF, or set grading.figures.mode: off"))
    return out


def check_gradescope(config: dict) -> List[Check]:
    how = "uv sync --extra gradescope   then   uv run playwright install chromium"
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return [Check("Gradescope", "todo", "the Gradescope connection is not installed (optional)", how)]
    try:
        with sync_playwright() as p:
            if not Path(p.chromium.executable_path).exists():
                return [Check("Gradescope", "todo", "Playwright's browser is not installed", "uv run playwright install chromium")]
    except Exception as e:
        return [Check("Gradescope", "warning", f"Playwright does not start: {str(e).splitlines()[0]}", how)]
    from lata.gradescope import DEFAULT_PROFILE
    profile = ((config.get("watch") or {}).get("gradescope") or {}).get("profile_dir") or DEFAULT_PROFILE
    session = Path(profile).expanduser() / "session.json"
    if not session.exists():
        return [Check("Gradescope", "todo", "not signed in yet", "the instructor runs: uv run python -m lata.gradescope login")]
    return [Check("Gradescope", "ok", f"signed in {(time.time() - session.stat().st_mtime) / 86400:.0f} day(s) ago",
                  "test: uv run python -m lata.gradescope check")]


def diagnose(config_path: Path) -> dict:
    config, error = None, ""
    if config_path.exists():
        try:
            config = yaml.safe_load(config_path.read_text()) or {}
        except yaml.YAMLError as e:
            error = " ".join(str(e).split())
    hw = hardware()
    dirs = ((config or {}).get("system") or {}).get("model_dirs") or DEFAULT_MODEL_DIRS
    where = Path(os.path.expanduser(str(dirs[0])))
    while not where.exists():
        where = where.parent
    hw["disk_free_gb"] = round(shutil.disk_usage(where).free / 1e9)
    checks = [Check("Python", "ok", f"{platform.python_version()}" + ("" if shutil.which("uv") else "; uv is not on the PATH")), check_latex()]
    if hw["machine"] in ("x86_64", "i386") and platform.system() == "Darwin":
        checks.append(Check("Computer", "warning", "an Intel Mac has no GPU that can run a grading model at a useful speed"))
    elif platform.system() == "Windows":
        checks.append(Check("Computer", "warning", "LaTA has not been tried on Windows", "WSL2 (Ubuntu) is the safer way"))
    elif not hw["gpu_gb"]:
        checks.append(Check("Computer", "warning", "no GPU found that LaTA knows how to measure. Without one, grading would take minutes to hours per problem"))
    checks += check_models(config or {}, hw) + check_config(config_path, config, error) + check_gradescope(config or {})
    return {"hardware": hw, "checks": [asdict(c) for c in checks], "suggested_models": [models.as_dict(c) for c in models.choices(hw["gpu_gb"])]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Check this computer and the LaTA setup; changes nothing")
    ap.add_argument("--config", type=Path, default=None, help="default: config.watch.yaml if there is one, else config.yaml")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    d = diagnose(a.config or (Path("config.watch.yaml") if Path("config.watch.yaml").exists() else Path("config.yaml")))
    failed = any(c["status"] == "missing" for c in d["checks"])
    if a.json:
        print(json.dumps(d, indent=2))
        return int(failed)
    hw = d["hardware"]
    print(f"💻 {hw['chip'] or hw['machine']}, {hw['memory_gb']} GB memory, {hw['os']}; {hw['disk_free_gb']} GB of disk free")
    print(f"   {hw['gpu'] or 'no known GPU'}" + (f": about {hw['gpu_gb']:.0f} GB usable for a model" if hw["gpu_gb"] else "") + "\n")
    for c in d["checks"]:
        print(f"{MARK[c['status']]} {c['area']}: {c['message']}" + (f"\n      → {c['fix']}" if c["fix"] else ""))
    if any(c["area"] == "Grading model" and c["status"] == "ok" for c in d["checks"]):
        print("\nYou have a grading model. Others that fit: --json")
        return int(failed)
    print("\nGrading models that fit this computer, best first:")
    for m in d["suggested_models"]:
        room = "" if m["weights_gb"] + 10 < hw["disk_free_gb"] else "  ⚠️  not enough disk space"
        print(f"  • {m['title']}: {m['weights_gb']:.0f} GB download, needs about {m['needs_gb']:.0f} GB with {m['concurrency']} slots; "
              f"{'grades plots' if m['images'] else 'cannot grade plots'}{room}\n      {m['evidence']}\n      {m['install']}")
    if not d["suggested_models"]:
        print("  none. The smallest model worth trying needs about 24 GB for the GPU. See \"If no model fits\" in docs/agents/SETUP.md.")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
