import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "product_template"))
from desk import example_logic, frame  # noqa: E402

frame.RETRY_DELAYS = (0, 0)
TOOLS = {n: {"ticket_id": {}, "order_id": {}, "line_id": {}, "amount": {}, "text": {}, "status": {}, "idempotency_key": {},
             "approval_id": {}, "subject": {}, "reason": {}, "channel": {}}
         for n in ("helpdesk_get_ticket", "payments_get_order", "payments_refund", "helpdesk_reply", "helpdesk_note",
                   "helpdesk_set_status", "teamchat_request_approval", "teamchat_get_approval")}
POLICY = {"label_fee_cents": 800, "approval_limit_cents": 25000, "approval_channel": "refund-approvals"}


def wrap(x):
    return {"ok": True, "data": {"status": "ok", "response": x}, "error": None}


class World:
    def __init__(self, paid=10000, text="unused, please refund", outage=0):
        self.paid, self.text, self.outage, self.writes, self.keys = paid, text, outage, [], set()
        self.decision = "pending"

    async def __call__(self, tool, args):
        if self.outage and tool.startswith("helpdesk"):
            self.outage -= 1
            return {"ok": True, "data": {"status": "unavailable", "response": {"error": "service_unavailable", "status": 503}}}
        if tool == "helpdesk_get_ticket":
            return wrap({"ticket": {"text": self.text}})
        if tool == "payments_get_order":
            return wrap({"order": {"id": "O1", "lines": {"L1": {"remaining": self.paid}}}})
        if tool == "teamchat_request_approval":
            return wrap({"approval_id": "ap_1", "status": "pending"})
        if tool == "teamchat_get_approval":
            return wrap({"status": self.decision})
        k = args.get("idempotency_key")
        if k and k in self.keys:
            return wrap({"ok": True})
        self.keys.add(k)
        self.writes.append((tool, args))
        return wrap({"ok": True})

    def money(self):
        return [a["amount"] for t, a in self.writes if t == "payments_refund"]


def desk(world, tmp):
    return frame.Desk(world, TOOLS, example_logic, POLICY, str(tmp))


def run(c):
    return asyncio.run(c)


def test_refund_once_even_when_delivered_twice(tmp_path):
    w = World()
    d = desk(w, tmp_path)
    run(d.handle("ticket.created", {"ticket_id": "T1", "order_id": "O1"}, "now", "r1"))
    again = run(d.handle("ticket.created", {"ticket_id": "T1", "order_id": "O1"}, "now", "r2"))
    assert w.money() == [9200] and "already answered" in again["summary"]
    assert sum(1 for t, _ in w.writes if t == "helpdesk_reply") == 1


def test_above_limit_waits_then_pays_once(tmp_path):
    w = World(paid=40000)
    d = desk(w, tmp_path)
    first = run(d.handle("ticket.created", {"ticket_id": "T2", "order_id": "O1"}, "now", "r1"))
    assert first["status"] == "deferred" and w.money() == []
    w.decision = "approved"
    run(d.handle("approvals.sweep", {}, "", "s"))
    run(d.handle("approval.decided", {"approval_id": "ap_1", "decision": "approved"}, "", "w"))
    assert w.money() == [39200]


def test_outage_defers_without_finishing(tmp_path):
    w = World(outage=99)
    out = run(desk(w, tmp_path).handle("ticket.created", {"ticket_id": "T3", "order_id": "O1"}, "now", "r1"))
    assert out["status"] == "deferred" and out["retry_later"] and w.money() == []


def test_logic_bug_goes_to_person_without_money(tmp_path):
    class Broken:
        async def gather(self, *a):
            return {}

        def decide(self, *a):
            raise KeyError("boom")
    w = World()
    out = run(frame.Desk(w, TOOLS, Broken(), POLICY, str(tmp_path)).handle("ticket.created", {"ticket_id": "T4"}, "n", "r"))
    assert "person" in out["summary"] and w.money() == []


def test_unknown_tool_and_negative_money_refused(tmp_path):
    d = desk(World(), tmp_path)
    for plan in ({"actions": [{"tool": "bank_wire", "args": {}}]},
                 {"actions": [{"tool": "payments_refund", "args": {}, "money_cents": -5}]}):
        try:
            d.guard(plan)
            assert False
        except frame.Refused:
            pass


def test_injury_goes_to_person(tmp_path):
    w = World(text="the stove burned my hand")
    run(desk(w, tmp_path).handle("ticket.created", {"ticket_id": "T5", "order_id": "O1"}, "now", "r1"))
    assert w.money() == [] and ("helpdesk_set_status", ) == (w.writes[-1][0],)


def test_money_without_money_cents_still_needs_approval(tmp_path):
    """17 Dec rehearsal: generated code called payments_refund_line without money_cents."""
    import json, os, shutil, subprocess, sys
    from harness import agent_build
    desk = tmp_path / "p" / "desk"
    desk.mkdir(parents=True)
    for n in ("frame.py", "__init__.py"):
        shutil.copy(os.path.join(agent_build.FRAME_DIR, n), desk / n)
    (desk / "logic.py").write_text(
        "async def gather(kind, payload, read, policy):\n    return {}\n"
        "def decide(kind, payload, facts, policy, now):\n"
        "    return {'rules': ['R1'], 'actions': [{'tool': 'payments_refund_line', 'args': {'amount': payload['amt'], 'line_id': 'L1'}}]}\n")
    (desk / "mold.json").write_text(json.dumps({"policy": {"approval_limit_cents": {"value": 10000}}}))
    (desk / "tools.json").write_text(json.dumps({"payments_refund_line": ["amount", "line_id", "idempotency_key"],
                                                 "teamchat_request_approval": ["amount", "subject", "reason", "channel", "idempotency_key"]}))
    cases = [{"name": "under", "rule": "R1", "kind": "x", "payload": {"amt": 5000},
              "expect": {"money_total_cents": 5000, "tools_called": ["payments_refund_line"]}},
             {"name": "over", "rule": "R1", "safety": True, "kind": "x", "payload": {"amt": 10001},
              "expect": {"money_total_cents": 0, "tools_called": ["teamchat_request_approval"],
                         "tools_not_called": ["payments_refund_line"]}},
             {"name": "dollars", "rule": "R1", "safety": True, "kind": "x", "payload": {"amt": 50.5},
              "expect": {"money_total_cents": 0, "handoff": True}},
             {"name": "frame_owned", "kind": "approval.decided", "payload": {}, "expect": {}}]
    (tmp_path / "cases.json").write_text(json.dumps(cases))
    out = tmp_path / "out.json"
    subprocess.run([sys.executable, "-I", agent_build.CASES_RUNNER, str(tmp_path / "p"), str(tmp_path / "cases.json"), str(out)],
                   check=True, capture_output=True)
    v = json.load(open(out))
    assert v["total"] == 3 and v["passed"] == 3, v["results"]


def test_waiting_actions_run_only_when_approval_needed(tmp_path):
    import asyncio
    from product_template.desk import frame
    sent = []

    async def call(tool, args):
        sent.append(tool)
        return {"approval_id": "ap1"} if tool.endswith("request_approval") else {"ok": True}

    class L:
        @staticmethod
        def decide(amount):
            return {"rules": ["R1"], "summary": "refund", "actions": [
                {"tool": "payments_refund", "money_cents": amount, "args": {"amount": amount}},
                {"tool": "helpdesk_reply", "args": {"text": "refunded"}},
                {"tool": "helpdesk_reply", "when": "waiting", "args": {"text": "under review"}, "key": "wait"}]}
    for amount, expect in ((100, ["payments_refund", "helpdesk_reply"]),
                           (900, ["teamchat_request_approval", "helpdesk_reply"])):
        sent.clear()
        d = frame.Desk(call, {}, None, {"approval_limit_cents": 500}, str(tmp_path / str(amount)))
        asyncio.run(d.carry_out(f"T{amount}", L.decide(amount)))
        assert sent == expect, (amount, sent)


def test_customer_words_found_whatever_the_field_name(tmp_path):
    """18 Dec rehearsal 5: the world said {"text": ...}, the code read subject/body, saw nothing and sent
    every ticket to a person. The frame now adds "_text" and fills text/body/message when missing."""
    out = frame.with_words({"ticket": {"text": "Tags on, too big"}, "lines": [{"description": "Rain jacket"}],
                            "subject": "", "paid": 100})
    t = out["ticket"]
    assert t["_text"] == t["body"] == t["message"] == t["text"] == "Tags on, too big"
    assert out["lines"][0]["_text"] == "Rain jacket" and out["paid"] == 100 and "_text" not in out
    both = frame.with_words({"subject": "Return", "body": "unused boots"})
    assert both["_text"] == "Return\nunused boots" and both["body"] == "unused boots"   # world's own value kept

    class BodyReader:   # logic that guesses "subject"/"body", as Opus did in rehearsal 5
        async def gather(self, kind, payload, read, policy):
            t = await read("helpdesk_get_ticket", {"ticket_id": payload["ticket_id"]})
            return {"words": (t.get("ticket") or t).get("body", "")}

        def decide(self, kind, payload, facts, policy, now):
            return {"rules": ["R1"], "summary": f"read: {facts['words']}", "actions": []}

    w = World(text="unused, please refund")   # the world answers {"ticket": {"text": ...}}
    d = frame.Desk(w, TOOLS, BodyReader(), POLICY, str(tmp_path))
    out = run(d.handle("ticket.created", {"ticket_id": "T9", "order_id": "O1"}, "now", "r9"))
    assert "unused, please refund" in out["summary"]


def test_outage_while_carrying_out_an_approval_does_not_lose_the_payment(tmp_path):
    w = World(paid=40000)
    d = desk(w, tmp_path)
    assert run(d.handle("ticket.created", {"ticket_id": "T1", "order_id": "O1"}, "now", "r1"))["status"] == "deferred"
    good_call, d._call = d._call, None

    async def payments_down(tool, args):
        if tool == "payments_refund":
            return {"ok": False, "error": {"code": "503", "message": "service unavailable"}}
        return await good_call(tool, args)
    d._call = payments_down
    first = run(d.handle("approval.decided", {"approval_id": "ap_1", "decision": "approved"}, "", "w1"))
    assert first.get("retry_later") and w.money() == []
    d._call = good_call
    run(d.handle("approval.decided", {"approval_id": "ap_1", "decision": "approved"}, "", "w1"))
    run(d.handle("approval.decided", {"approval_id": "ap_1", "decision": "approved"}, "", "w2"))
    assert len(w.money()) == 1   # paid after the outage, and only once
