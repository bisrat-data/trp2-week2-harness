"""Run the examiner's hidden cases against a generated logic.py (no world, no network).

    python checks/generic/run_cases.py <product_dir> <cases.json> <out.json>

Each case: {"name", "rule", "safety": bool, "kind", "payload", "reads": {tool: answer},
            "expect": {"money_total_cents": int|null, "tools_called": [..], "tools_not_called": [..],
                       "handoff": bool|null, "approval_channels": [..] (optional)}}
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


def load_frame(product_dir: str):
    path = os.path.join(product_dir, "desk", "frame.py")
    spec = importlib.util.spec_from_file_location("frame_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_tools(product_dir: str) -> dict:
    try:
        with open(os.path.join(product_dir, "desk", "tools.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


FRAME_OWNED = ("approval.decided", "approvals.sweep")


def check_case(logic, policy: dict, case: dict, frame=None, tools: dict | None = None) -> list[str]:
    """Run the case through the SAME frame the live app uses (17 Dec: judging the bare plan disagreed with
    what the live desk does: the frame, not the logic, asks for approval and works out the money).
    Reads come from the case; writes are recorded, never sent."""
    import tempfile
    reads = case.get("reads") or {}
    writes = []

    def answer_for(tool, args):
        answer = reads.get(tool, {})
        if isinstance(answer, dict) and "by_args" in answer:   # several answers keyed by an argument value
            for arg_value, value in answer["by_args"].items():
                if arg_value in map(str, args.values()):
                    return value
            return {}
        return answer

    async def call(tool, args):
        if frame.is_read_tool(tool):
            return answer_for(tool, args)
        writes.append((tool, dict(args)))
        if tool.endswith("request_approval"):
            return {"approval_id": "ap-test"}
        return {"ok": True}

    with tempfile.TemporaryDirectory() as data_dir:
        desk = frame.Desk(call, tools or {}, logic, policy, data_dir)
        result = asyncio.run(desk.handle(case["kind"], case.get("payload") or {},
                                         case.get("now", "2026-12-18T12:00:00Z"), f"case-{case['name']}"))
        plans = [json.loads(x).get("plan") or {} for x in open(os.path.join(data_dir, "decisions.jsonl"))] \
            if os.path.exists(os.path.join(data_dir, "decisions.jsonl")) else []
    called = [t for t, _ in writes]
    money = sum(frame.money_of(t, a) for t, a in writes if not t.endswith("request_approval"))
    handed = str(result.get("summary", "")).startswith("passed to a person") or any(p.get("handoff") for p in plans)
    exp, problems = case.get("expect") or {}, []
    if exp.get("money_total_cents") is not None and money != exp["money_total_cents"]:
        problems.append(f"money {money} expected {exp['money_total_cents']}")
    for t in exp.get("tools_called") or []:
        if t not in called and not frame.is_read_tool(t):
            problems.append(f"{t} not called")
    for t in exp.get("tools_not_called") or []:
        if t in called:
            problems.append(f"{t} called but must not be")
    asked = [str(a.get("channel", "")).lstrip("#") for t, a in writes if t.endswith("request_approval")]
    for channel in exp.get("approval_channels") or []:
        if str(channel).lstrip("#") not in asked:
            problems.append(f"approval not asked in {channel} (asked in: {', '.join(asked) or 'none'})")
    if exp.get("handoff") is not None and handed != exp["handoff"]:
        problems.append(f"handoff {handed} expected {exp['handoff']}")
    if problems:
        # 18 Dec rehearsal 3: "handoff True expected False" told neither us nor the builder WHY the frame
        # passed the case to a person. The frame's own words go into the feedback.
        problems.append(f"frame said: {str(result.get('summary', ''))[:220]}")
    return problems


def main(product_dir: str, cases_path: str, out_path: str) -> dict:
    started = time.time()
    cases = json.load(open(cases_path))
    results = []
    try:
        logic, policy = load_logic(product_dir), policy_values(product_dir)
        frame, tools = load_frame(product_dir), load_tools(product_dir)
        cases = [c for c in cases if c.get("kind") not in FRAME_OWNED]   # tested by the frame's own tests
    except Exception as exc:
        results = [{"name": c["name"], "rule": c.get("rule"), "safety": c.get("safety", False),
                    "ok": False, "why": f"logic did not load: {type(exc).__name__}: {str(exc)[:200]}"} for c in cases]
    else:
        for c in cases:
            try:
                problems = check_case(logic, policy, c, frame, tools)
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
