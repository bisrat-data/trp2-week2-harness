"""The gate: a build goes live only if every examiner check passes on it.

Run: python checks/gate.py <product_dir> <version> <out_json>
Writes a verdict file (pass/fail, counts, failing check names) from the real pytest output.
The checks folder is in the harness repo; the product repo never contains it.
"""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run_gate(product_dir: str, version: str, out_json: str) -> dict:
    env = {**os.environ, "PRODUCT_DIR": os.path.abspath(product_dir)}
    started = time.time()
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(HERE / "halden")],
                          cwd=str(HERE.parent), env=env, capture_output=True, text=True)
    tail = done.stdout.strip().splitlines()[-1] if done.stdout.strip() else done.stderr[-300:]
    passed = int(m.group(1)) if (m := re.search(r"(\d+) passed", tail)) else 0
    failed = int(m.group(1)) if (m := re.search(r"(\d+) failed", tail)) else 0
    verdict = {"version": version, "verdict": "pass" if done.returncode == 0 else "fail",
               "passed": passed, "failed": failed, "seconds": round(time.time() - started, 2),
               "failing": [l[7:] for l in done.stdout.splitlines() if l.startswith("FAILED ")],
               "summary_line": tail, "at": time.time()}
    os.makedirs(os.path.dirname(os.path.abspath(out_json)), exist_ok=True)
    with open(out_json, "w") as f:
        json.dump(verdict, f, indent=2)
    return verdict


if __name__ == "__main__":
    print(json.dumps(run_gate(sys.argv[1], sys.argv[2], sys.argv[3]), indent=2))
