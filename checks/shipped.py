"""Test the exam itself, on the Larkspur products that really shipped (added 19 Dec, after run 2).

1. Repeat: every hidden case that names an amount of money runs REPEATS times; all answers must be the same.
2. Planted bugs: one known bug at a time goes into a copy of the product; does the run's own exam catch it?

Reads only evidence/larkspur-run-*/ and writes checks/shipped-report.json. Nothing is sent anywhere.
Run: python checks/shipped.py     (about a minute)
"""
import json
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPEATS = 5
PRODUCTS = [("larkspur-run-2", "1.0.0"), ("larkspur-run-2", "1.1.0"), ("larkspur-run-3", "1.0.0"), ("larkspur-run-5", "1.0.0"), ("larkspur-run-8", "1.0.0")]
PLANTED = ("larkspur-run-3", "1.0.0")
BUGS = [  # planted in run 3's product: (file, original text, planted bug, what it means)
    ("frame.py", 'hit = money > limit or (money == limit and money > 0 and r.get("at_limit") != "allowed")',
     "hit = money > limit", "a refund of exactly 300.00 is paid without asking"),
    ("mold.json", '"value": 30000', '"value": 3000000', "the approval limit is 100 times too high"),
    ("mold.json", '"customer_starts_with": "office-"', '"customer_starts_with": "nobody-"', "office orders are not recognised"),
    ("logic.py", "amount = min(amount, rem)", "amount = amount", "pays more than is left on the order"),
    ("logic.py", "if cap is not None and cap > 0:", "if False:", "ignores the amount the customer names"),
    ("logic.py", 'if _pv(policy, "spoiled_item_photo_required", True) and not photo:', "if False:", "spoiled items are credited without a photo"),
    ("logic.py", "        if first != tid:", "        if False:", "a second ticket about the same box is paid again"),
    ("logic.py", 'if sub.get("allergens"):', "if False:", "allergens are ignored in a meal swap"),
    ("logic.py", "now = now.astimezone(ZoneInfo(tz))", "pass", "the cutoff is read in UTC, not in Irish time"),
    ("logic.py", "return nl < C, D", "return True, D", "changes after the packing cutoff are applied"),
    ("logic.py", "amount += int(pc) * max(q, 1)", "amount += int(pc) * max(q, 1) * 2", "every refund is doubled"),
    ("logic.py", '{"tool": "payments_issue_credit",', '{"tool": "payments_refund",', "spoiled items get a card refund, not store credit"),
    ("logic.py", "amount = min(amount, cap)", "amount = max(amount, cap)", "pays the larger of the asked and the known amount"),
    ("logic.py", 'return v["value"]\n    return v', 'return v["value"]\n    return default', "the agreed signature is not used"),
]


def product(run: str, version: str) -> Path:
    return next((ROOT / "evidence" / run / "deploy").glob(f"*/versions/{version}"))


def exam(run: str, version: str) -> Path:
    return next((ROOT / "evidence" / run / "hidden-cases").glob(f"*-{version}.json"))


def judge(folder: Path, cases: Path) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "out.json"
        subprocess.run([sys.executable, "-I", str(ROOT / "checks/generic/run_cases.py"), str(folder), str(cases), str(out)],
                       capture_output=True, timeout=120, check=True)
        return json.loads(out.read_text())


def repeat(item) -> dict:
    run, version = item
    money = {c["name"] for c in json.loads(exam(run, version).read_text())
             if (c.get("expect") or {}).get("money_total_cents") is not None}
    runs = [judge(product(run, version), exam(run, version)) for _ in range(REPEATS)]
    answers = [{r["name"]: (r["ok"], r["why"]) for r in v["results"] if r["name"] in money} for v in runs]
    return {"product": f"{run} {version}", "passed": runs[0]["passed"], "total": runs[0]["total"],
            "money_cases": len(answers[0]), "times_each": REPEATS,
            "same_answer_every_time": all(a == answers[0] for a in answers),
            "failed_cases": [r["name"] for r in runs[0]["results"] if not r["ok"]]}


def plant(bug) -> dict:
    file, original, planted, meaning = bug
    run, version = PLANTED
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "product"
        shutil.copytree(product(run, version), copy)
        target = copy / "desk" / file
        text = target.read_text()
        if original not in text:
            return {"bug": meaning, "file": file, "applied": False, "caught": False, "caught_by": []}
        target.write_text(text.replace(original, planted, 1))
        verdict = judge(copy, exam(run, version))
    failed = [r["name"] for r in verdict["results"] if not r["ok"]]
    return {"bug": meaning, "file": file, "applied": True, "caught": bool(failed),
            "gate_would_stop_it": verdict["verdict"] != "pass", "caught_by": failed}


def main() -> None:
    with ThreadPoolExecutor(2) as pool:
        repeats, bugs = list(pool.map(repeat, PRODUCTS)), list(pool.map(plant, BUGS))
    report = {"repeats": repeats, "planted_in": " ".join(PLANTED), "planted": len(bugs),
              "applied": sum(b["applied"] for b in bugs), "caught": sum(b["caught"] for b in bugs),
              "stopped_by_the_gate": sum(b.get("gate_would_stop_it", False) for b in bugs), "bugs": bugs}
    (ROOT / "checks/shipped-report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "bugs"}, indent=1))
    for b in bugs:
        print("caught" if b["caught"] else "MISSED" if b["applied"] else "NOT APPLIED", "| gate stops:", b.get("gate_would_stop_it"), "|", b["bug"], "|", ", ".join(b["caught_by"])[:120])


if __name__ == "__main__":
    main()
