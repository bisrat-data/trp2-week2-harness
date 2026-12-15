"""Plant known bugs in the refund desk one at a time and see which the checks catch.

Brief: "How would you know your checks are weak? Plant a few bugs on purpose" (DeMillo et al. 1978).
Writes checks/mutation-report.json from the real pytest results. Run: python checks/mutants.py
"""

import json
import shutil
import subprocess
import sys
import tempfile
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


def main() -> int:
    report, caught = [], 0
    for file, original, bug, meaning in MUTANTS:
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(ROOT / "product_template", Path(tmp) / "product_template")
            shutil.copytree(ROOT / "checks", Path(tmp) / "checks")
            target = Path(tmp) / "product_template" / "refund_desk" / file
            text = target.read_text()
            if original not in text:
                report.append({"bug": meaning, "result": "mutant not applied (text not found)"})
                continue
            target.write_text(text.replace(original, bug, 1))
            run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "checks/halden"], cwd=tmp,
                                 capture_output=True, text=True)
            killed = run.returncode != 0
            caught += killed
            report.append({"bug": meaning, "file": file, "caught": killed,
                           "first_failure": next((l for l in run.stdout.splitlines() if l.startswith("FAILED")), "")})
    summary = {"mutants": len(MUTANTS), "caught": caught, "details": report}
    (ROOT / "checks" / "mutation-report.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"caught {caught} of {len(MUTANTS)} planted bugs")
    for r in report:
        print(("CAUGHT " if r.get("caught") else "MISSED ") + r["bug"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
