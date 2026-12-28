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
Grading models by hardware: what to install on a machine with a given amount of memory for
its GPU, and what is known about each. Used by `lata.doctor`; the setup guide for agents
(docs/agents/SETUP.md) goes by what the doctor prints.

`agreement` is the share of rubric items graded the same as a reference grading by a much
larger commercial model, on past homework of the author's courses. Models without a number
have not been measured, and nothing smaller than these has been tried for grading.
"""

import json
from dataclasses import asdict, dataclass
from typing import List, Optional

GB_PER_SLOT = 1.5        # context for one grading slot (32k tokens), on the safe side
GB_OVERHEAD = 2.0


@dataclass
class Model:
    key: str
    title: str
    weights_gb: float            # download size, with the vision projector
    images: bool                 # can grade plots
    evidence: str
    install: str                 # one command
    grader_model: str            # for system.grader.model
    server: str = "llama.cpp"    # or "ollama"
    tested: bool = False         # this very file has graded homework with LaTA or in the benchmark

    def needs_gb(self, slots: int = 2) -> float:
        return self.weights_gb + GB_OVERHEAD + slots * GB_PER_SLOT


def _hf(repo: str, *files: str) -> str:
    include = " ".join(f'"{f}"' for f in files)
    return (f"uvx --from huggingface_hub hf download {repo} --include {include} "
            f"--local-dir ~/models/{repo.split('/')[1]}")


_NEXT, _27B = "unsloth/Qwen3.8-Flash-Next-GGUF", "unsloth/Qwen3.8-27B-GGUF"

# Best first
CATALOG = [
    Model("qwen3.8-flash-next-q4", "Qwen3.8-Flash-Next, UD-Q4_K_XL", 112.2, True,
          "the reference setup: has graded full classes, 0.95 agreement on 100 submissions",
          _hf(_NEXT, "UD-Q4_K_XL/*", "mmproj-F16.gguf"), "Qwen3.8-Flash-Next", tested=True),
    Model("qwen3.8-flash-next-iq3", "Qwen3.8-Flash-Next, UD-IQ3_XXS", 84.5, True,
          "the reference model at stronger compression; this version has not been measured",
          _hf(_NEXT, "UD-IQ3_XXS/*", "mmproj-F16.gguf"), "Qwen3.8-Flash-Next"),
    Model("gpt-oss-120b", "gpt-oss:120b (Ollama)", 65.0, False,
          "graded a 180-student course for a term, 0.87 agreement on 500 submissions",
          "ollama pull gpt-oss:120b", "gpt-oss:120b", server="ollama", tested=True),
    Model("qwen3.8-27b-q8", "Qwen3.8-27B, Q8_0", 29.9, True,
          "0.92 agreement, but on 5 submissions only: promising, not established",
          _hf(_27B, "Qwen3.8-27B-Q8_0.gguf", "mmproj-F16.gguf"), "Qwen3.8-27B", tested=True),
    Model("qwen3.8-27b-q4", "Qwen3.8-27B, UD-Q4_K_XL", 18.6, True,
          "the same model at stronger compression; this version has not been measured",
          _hf(_27B, "Qwen3.8-27B-UD-Q4_K_XL.gguf", "mmproj-F16.gguf"), "Qwen3.8-27B"),
]


@dataclass
class Choice:
    model: Model
    slots: int                   # suggested grading.concurrency


def choices(gpu_gb: Optional[float]) -> List[Choice]:
    """The models that fit in `gpu_gb` of GPU memory, best first; at most one version of each."""
    found, seen = [], set()
    for m in CATALOG if gpu_gb else []:
        slots = next((n for n in (4, 2) if m.needs_gb(n) <= gpu_gb), None)
        if slots and m.grader_model not in seen:
            seen.add(m.grader_model)
            found.append(Choice(m, slots))
    return found


def as_dict(c: Choice) -> dict:
    return {**asdict(c.model), "needs_gb": c.model.needs_gb(c.slots), "concurrency": c.slots}


if __name__ == "__main__":
    print(json.dumps([asdict(m) for m in CATALOG], indent=2))
