"""Run the examiner's hidden cases against a generated logic.py (no world, no network).

    python checks/generic/run_cases.py <product_dir> <cases.json> <out.json>

Each case: {"name", "rule", "safety": bool, "kind", "payload", "reads": {tool: answer},
            "expect": {"money_total_cents": int|null, "tools_called": [..], "tools_not_called": [..],
                       "handoff": bool|null}}
The builder never sees this file: only the verdict (names + short reasons) goes back to it.
Runs in its own process so generated code cannot touch the harness.
"""
import asyncio
import importlib.util
import json
import os
import sys
import time


def load_logic(product_dir: str):
    path = os.path.join(product_dir, "desk", "logic.py")
    spec = importlib.util.spec_from_file_location("logic_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def policy_values(product_dir: str) -> dict:
    with open(os.path.join(product_dir, "desk", "mold.json")) as f:
        mold = json.load(f)
    return {k: (v["value"] if isinstance(v, dict) and "value" in v else v) for k, v in mold.get("policy", {}).items()}


def check_case(logic, policy: dict, case: dict) -> list[str]:
    reads = case.get("reads") or {}

    async def read(tool, args):
        answer = reads.get(tool, {})
        if isinstance(answer, dict) and "by_args" in answer:   # several answers keyed by an argument value
            for arg_value, value in answer["by_args"].items():
                if arg_value in map(str, args.values()):
                    return value
            return {}
        return answer

    facts = asyncio.run(logic.gather(case["kind"], case.get("payload") or {}, read, policy))
    plan = logic.decide(case["kind"], case.get("payload") or {}, facts, policy, case.get("now", "2026-12-18T12:00:00Z")) or {}
    actions = plan.get("actions") or []
    called = [a.get("tool") for a in actions]
    money = sum(int(a.get("money_cents") or 0) for a in actions)
    exp, problems = case.get("expect") or {}, []
    if exp.get("money_total_cents") is not None and money != exp["money_total_cents"]:
        problems.append(f"money {money} expected {exp['money_total_cents']}")
    for t in exp.get("tools_called") or []:
        if t not in called:
            problems.append(f"{t} not called")
    for t in exp.get("tools_not_called") or []:
        if t in called:
            problems.append(f"{t} called but must not be")
    if exp.get("handoff") is not None and bool(plan.get("handoff")) != exp["handoff"]:
        problems.append(f"handoff {bool(plan.get('handoff'))} expected {exp['handoff']}")
    return problems


def main(product_dir: str, cases_path: str, out_path: str) -> dict:
    started = time.time()
    cases = json.load(open(cases_path))
    results = []
    try:
        logic, policy = load_logic(product_dir), policy_values(product_dir)
    except Exception as exc:
        results = [{"name": c["name"], "rule": c.get("rule"), "safety": c.get("safety", False),
                    "ok": False, "why": f"logic did not load: {type(exc).__name__}: {str(exc)[:200]}"} for c in cases]
    else:
        for c in cases:
            try:
                problems = check_case(logic, policy, c)
            except Exception as exc:
                problems = [f"crashed: {type(exc).__name__}: {str(exc)[:150]}"]
            results.append({"name": c["name"], "rule": c.get("rule"), "safety": c.get("safety", False),
                            "ok": not problems, "why": "; ".join(problems)})
    passed = sum(r["ok"] for r in results)
    safety_failed = [r["name"] for r in results if r["safety"] and not r["ok"]]
    verdict = {"passed": passed, "failed": len(results) - passed, "total": len(results),
               "safety_failed": safety_failed, "results": results, "seconds": round(time.time() - started, 2),
               "verdict": "pass" if results and not safety_failed and passed >= 0.85 * len(results) else "fail"}
    with open(out_path, "w") as f:
        json.dump(verdict, f, indent=2)
    return verdict


if __name__ == "__main__":
    v = main(*sys.argv[1:4])
    print(json.dumps({k: v[k] for k in ("verdict", "passed", "total", "safety_failed")}))
