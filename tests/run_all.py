"""Run every test script: `uv run python tests/run_all.py`. Uses made-up students only."""
import os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
here = Path(__file__).parent


def run(t):
    return t, subprocess.run([sys.executable, str(t)], capture_output=True, text=True)


failed = []
# Each script works in its own temporary folder, so they can run side by side
with ThreadPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
    for t, r in pool.map(run, sorted(here.glob("test_*.py"))):
        last = [l for l in r.stdout.splitlines() if l.strip()][-1:] or ["(no output)"]
        print(f"{t.name:<22} {'ok ' if r.returncode == 0 else 'FAIL'}  {last[0].strip()}", flush=True)
        if r.returncode:
            failed.append(t.name)
            print("\n".join("    " + l for l in (r.stdout + r.stderr).splitlines()[-15:]))
sys.exit(1 if failed else 0)
