"""Plant known bugs in the refund desk one at a time and see which the checks catch.

Brief: "How would you know your checks are weak? Plant a few bugs on purpose" (DeMillo et al. 1978).
Writes checks/mutation-report.json from the real pytest results. Run: python checks/mutants.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MUTANTS = [  # (file, original text, planted bug, what it means)
    ("rules.py", "if day <= window:", "if day < window:", "day 30 treated as outside R1"),
    ("rules.py", "if biggest > policy.approval_limit_cents:", "if biggest >= policy.approval_limit_cents:", "$250 exactly asks approval"),
    ("rules.py", "after_fee = max(value - policy.label_fee_cents, 0)", "after_fee = value", "label fee forgotten"),
    ("rules.py", "    if facts.injury:\n", "    if False:\n", "injury not handed to a person"),
    ("rules.py", "if returns_last_90 > policy.handoff_returns_over:", "if returns_last_90 > 99:", "repeat returner not handed off"),
    ("rules.py", "cents = min(round_cents(value), line.remaining)", "cents = round_cents(value)", "R6 cap removed"),
    ("rules.py", "if line.final_sale:", "if False:", "final sale ignored"),
    ("rules.py", "if order.gift and", "if False and", "gift gets cash"),
    ("rules.py", "value = Decimal(line.paid) * Decimal(part_list) / Decimal(total)", "value = Decimal(part_list)", "kit part at list price"),
    ("app.py", 'if entry.get("done"):', "if False:", "duplicate approval pays twice"),
    ("app.py", 'if decision_word == "approved":', "if True:", "rejected approval still pays"),
    ("app.py", '"idempotency_key": key("refund", a.line_id)})\n                done.append(f"refund',
     '"idempotency_key": key("refund", a.line_id, time.time())})\n                done.append(f"refund', "refund key not stable"),
]


def run_checks(mutant=None) -> dict:
    """Copy product + checks + harness to a temporary folder, plant one bug, run every check there.
    Until 19 Dec the harness folder was not copied, so one check failed with ModuleNotFoundError for every
    bug and the report counted that as "caught". Now the clean copy must pass first, and only failures
    count that are not import or collection errors."""
    with tempfile.TemporaryDirectory() as tmp:
        for folder in ("product_template", "checks", "harness"):
            shutil.copytree(ROOT / folder, Path(tmp) / folder, ignore=shutil.ignore_patterns("__pycache__"))
        if mutant:
            file, original, bug, _ = mutant
            target = Path(tmp) / "product_template" / "refund_desk" / file
            text = target.read_text()
            if original not in text:
                return {"applied": False, "failed": []}
            target.write_text(text.replace(original, bug, 1))
        env = {k: v for k, v in os.environ.items() if k != "PRODUCT_DIR"}
        env.update(SIMHOURS_WORKDIR=str(Path(tmp) / "work"), COLUMNS="200")
        run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "checks/halden"],
                             cwd=tmp, env=env, capture_output=True, text=True)
        lines = [l for l in run.stdout.splitlines() if l.startswith(("FAILED", "ERROR"))]
        broken = [l for l in lines if l.startswith("ERROR") or "ModuleNotFoundError" in l or "ImportError" in l]
        return {"applied": True, "code": run.returncode, "broken": broken,
                "failed": [l.split(" - ")[0].removeprefix("FAILED ") for l in lines if l not in broken]}


def main() -> int:
    clean = run_checks()
    if clean["code"] != 0:
        print("The clean product does not pass, so nothing can be measured:", clean["failed"] + clean["broken"])
        return 1
    with ThreadPoolExecutor(3) as pool:   # three at a time: the laptop has two cores
        results = list(pool.map(run_checks, MUTANTS))
    report = []
    for (file, _, _, meaning), r in zip(MUTANTS, results):
        report.append({"bug": meaning, "file": file, "applied": r["applied"], "caught": bool(r["failed"]),
                       "caught_by": r["failed"], "not_counted": r.get("broken", [])})
    caught = sum(r["caught"] for r in report)
    summary = {"mutants": len(MUTANTS), "caught": caught, "clean_copy_passes": True, "details": report}
    (ROOT / "checks" / "mutation-report.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"caught {caught} of {len(MUTANTS)} planted bugs")
    for r in report:
        print(("CAUGHT " if r["caught"] else "MISSED ") + r["bug"], "|", len(r["caught_by"]), "checks:",
              ", ".join(t.split("::")[-1] for t in r["caught_by"][:4]), "" if r["applied"] else "(text not found)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
