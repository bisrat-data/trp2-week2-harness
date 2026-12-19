"""Approval rules found in discovery (19 Dec): above or at the limit, changes without money, several
approvers. Halden ("$250 exactly does not") and Larkspur ("300.00 or more", office orders) are both here."""
import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "product_template"))
from desk import frame  # noqa: E402

from harness import agent_build, pipeline  # noqa: E402

TOOLS = dict.fromkeys(("orders_get", "payments_refund", "payments_issue_credit", "orders_update_address", "helpdesk_reply",
                       "helpdesk_set_status", "helpdesk_merge", "subscription_skip", "kitchen_file_packing_report",
                       "teamchat_post", "teamchat_request_approval", "teamchat_get_approval"), {})
MONEY = {"id": "accounts", "applies_to": "money", "limit": "approval_limit_cents", "at_limit": "needs_approval",
         "channel": "#accounts", "approver": "Aoife"}
OFFICE = {"id": "office", "applies_to": "changes", "customer_starts_with": "office-", "channel": "#office-orders"}
LARKSPUR = {"approval_limit_cents": 30000, "approval_channel": "#accounts", "approval_rules": [MONEY, OFFICE]}
HALDEN = {"approval_limit_cents": 25000, "approval_channel": "refund-approvals"}


class Desk:
    """The real frame with a pretend world and a logic that always returns the given actions."""

    def __init__(self, tmp, policy, actions, customer="cus-1", **plan):
        self.sent, self.fail = [], None

        class Logic:
            async def gather(self, kind, payload, read, policy):
                return {"order": await read("orders_get", {"order_id": "o"})}

            def decide(self, *a):
                return {"rules": ["R1"], "summary": "s", "actions": [dict(x) for x in actions], **plan}

            def handoff_actions(self, payload, reason, policy):
                return [{"tool": "helpdesk_reply", "key": "person", "args": {"ticket_id": payload["ticket_id"], "text": "a person"}}]

        async def call(tool, args):
            if tool == "orders_get":
                return {"id": "o", "customer": customer, "text": "office-party tomorrow"}
            if tool == self.fail:
                raise TimeoutError
            self.sent.append((tool, args))
            return {"approval_id": f"ap-{args['channel']}"} if tool.endswith("request_approval") else {"ok": True}
        self.desk = frame.Desk(call, TOOLS, Logic(), policy, str(tmp))

    def go(self, kind="ticket.created", **payload):
        return asyncio.run(self.desk.handle(kind, payload or {"ticket_id": "T"}, "now", "r"))

    def decide(self, channel, word="approved"):
        return self.go("approval.decided", approval_id=f"ap-{channel}", decision=word)

    def tools(self):
        return [t for t, _ in self.sent]

    def channels(self):
        return [a["channel"] for t, a in self.sent if t.endswith("request_approval")]


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(frame, "RETRY_DELAYS", (0,))


def refund(cents):
    return {"tool": "payments_refund", "args": {"amount": cents}}


ADDRESS = {"tool": "orders_update_address", "args": {"address": "22 Harbour Sq"}}
REPLY = {"tool": "helpdesk_reply", "args": {"text": "done"}}


@pytest.mark.parametrize("policy,cents,asks", [
    (HALDEN, 25000, False), (HALDEN, 25001, True),                                     # "$250 exactly does not"
    (LARKSPUR, 29999, False), (LARKSPUR, 30000, True), (LARKSPUR, 30001, True),        # "300.00 or more"
    ({**LARKSPUR, "approval_rules": [{**MONEY, "at_limit": "allowed"}]}, 30000, False),
    ({**HALDEN, "approval_limit_inclusive": True}, 25000, True),
    ({"approval_rules": [{**MONEY, "limit": "a_name_that_is_missing"}]}, 1, True),     # unclear -> ask
    ({"approval_rules": [{k: v for k, v in MONEY.items() if k != "at_limit"}], "approval_limit_cents": 30000}, 30000, True),
    ({"approval_limit_cents": 25000, "approval_rules": [OFFICE]}, 25001, True),        # the limit is never forgotten
    ({}, 999999, False)])
def test_above_or_at_the_limit(tmp_path, policy, cents, asks):
    d = Desk(tmp_path, policy, [refund(cents), REPLY])
    d.go()
    assert ("payments_refund" not in d.tools()) == asks and bool(d.channels()) == asks


def test_office_address_change_waits_and_runs_once_after_yes(tmp_path):
    d = Desk(tmp_path, LARKSPUR, [ADDRESS, REPLY, {**REPLY, "when": "waiting", "key": "w"}], customer="office-acme")
    assert d.go()["status"] == "deferred"
    assert d.channels() == ["office-orders"] and d.tools() == ["teamchat_request_approval", "helpdesk_reply"]
    d.decide("office-orders")
    d.decide("office-orders")                                                          # duplicate decision
    assert d.tools().count("orders_update_address") == 1 and d.tools().count("helpdesk_reply") == 2


def test_home_customer_and_housekeeping_need_nobody(tmp_path):
    # The customer's WORDS say "office-party": words are never evidence, only the id is.
    d = Desk(tmp_path / "a", LARKSPUR, [ADDRESS, REPLY])
    assert d.go()["status"] == "handled" and d.channels() == [] and "orders_update_address" in d.tools()
    tidy = [REPLY, {"tool": "helpdesk_merge", "args": {}}, {"tool": "kitchen_file_packing_report", "args": {}}]
    d = Desk(tmp_path / "b", LARKSPUR, tidy, customer="office-acme")
    assert d.go()["status"] == "handled" and d.channels() == []


def test_two_approvers_both_must_say_yes(tmp_path):
    d = Desk(tmp_path, LARKSPUR, [refund(40000)], customer="office-acme")
    d.go()
    assert sorted(d.channels()) == ["accounts", "office-orders"]
    assert "still waiting for office" in d.decide("accounts")["summary"] and "payments_refund" not in d.tools()
    d.decide("office-orders")
    assert d.tools().count("payments_refund") == 1


def test_one_no_stops_it_and_the_customer_hears(tmp_path):
    d = Desk(tmp_path, LARKSPUR, [refund(40000)], customer="office-acme")
    d.go()
    assert "person" in d.decide("office-orders", "rejected")["summary"]
    d.decide("accounts")
    assert "payments_refund" not in d.tools() and d.sent[-1][1]["ticket_id"] == "T"


def test_quick_yes_cannot_release_before_second_request_is_out(tmp_path):
    d = Desk(tmp_path, LARKSPUR, [refund(40000)], customer="office-acme")
    first_call, d.count = d.desk._call, 0

    async def second_request_fails(tool, args):
        if tool.endswith("request_approval"):
            d.count += 1
            if d.count > 1:
                raise TimeoutError
        return await first_call(tool, args)
    d.desk._call = second_request_fails
    assert d.go()["retry_later"]
    d.decide("accounts")
    assert "payments_refund" not in d.tools()
    d.desk._call = first_call
    d.go()                                                                             # the retry asks the second one
    d.decide("office-orders")
    assert d.tools().count("payments_refund") == 1


def test_generated_code_cannot_approve_itself_or_ask_for_nothing(tmp_path):
    d = Desk(tmp_path / "a", LARKSPUR, [refund(30000)], approved=True)
    d.go()
    assert "payments_refund" not in d.tools()
    d = Desk(tmp_path / "b", LARKSPUR, [REPLY], needs_approval=True)
    assert "holds no money or change" in d.go()["summary"]
    d = Desk(tmp_path / "c", LARKSPUR, [ADDRESS], needs_approval="office")             # a condition only the code sees
    d.go()
    assert d.channels() == ["office-orders"] and "orders_update_address" not in d.tools()


def test_questions_ask_one_thing():
    got = agent_build.one_thing_each([
        {"persona_id": "a", "question": "Which refunds need your approval? Does exactly the limit need approval?"},
        {"persona_id": "a", "question": "which refunds need your approval?"}, {"persona_id": "b", "question": "Why?"}])
    assert [q["question"] for q in got] == ["Which refunds need your approval?", "Does exactly the limit need approval?"]


def test_policy_pages_get_only_the_declared_argument():
    sent = []

    class W:
        async def call(self, tool, args):
            sent.append(args)
            return {"ok": True, "data": {"response": {"pages": [{"id": "changes"}]} if tool == "policy_list" else {"text": "48 hours"}}}
    text = asyncio.run(pipeline.read_policy_pages(W(), "t", {"policy_list": {}, "policy_read": {"page_id": {}}}))
    assert sent[1] == {"page_id": "changes"} and "48 hours" in text


def test_exam_that_contradicts_itself_is_found():
    """19 Dec rehearsal: opening the earlier ticket T-119 answered with T-120."""
    ticket = {"ticket_id": "T-120", "order_id": "O"}
    bad = {"name": "dup", "reads": {"helpdesk_search": ["T-119", "T-120"], "helpdesk_get_ticket": ticket, "orders_get": {"order_id": "O"}}}
    assert len(agent_build.exam_problems([bad])) == 1 and "T-119" in agent_build.exam_problems([bad])[0]
    wrapped = {"name": "dup", "reads": {"helpdesk_search": {"ticket_ids": ["T-119", "T-120"]}, "helpdesk_get_ticket": {"ticket": ticket}}}
    assert len(agent_build.exam_problems([wrapped])) == 1
    good = {**bad, "reads": {**bad["reads"], "helpdesk_get_ticket": {"by_args": {"T-119": {"ticket_id": "T-119"}, "T-120": ticket}}}}
    single = {"name": "one", "reads": {"helpdesk_search": ["T-120"], "helpdesk_get_ticket": ticket}}
    assert agent_build.exam_problems([good, single, {"name": "none"}]) == []


@pytest.mark.parametrize("cheat", [False, True])
def test_inspector_may_correct_answers_but_not_demands(tmp_path, monkeypatch, cheat):
    import json
    ticket = {"ticket_id": "T-2"}
    case = {"name": "dup", "safety": True, "expect": {"money_total_cents": 0},
            "reads": {"helpdesk_search": ["T-1", "T-2"], "helpdesk_get_ticket": ticket}}
    fixed = {**case, "reads": {**case["reads"], "helpdesk_get_ticket": {"by_args": {"T-1": {"ticket_id": "T-1"}, "T-2": ticket}}}}
    if cheat:
        fixed = {**fixed, "safety": False}
    answers = [{"cases": [case]}, {"cases": [fixed]}] + ([{"cases": [fixed]}] if cheat else [])   # two tries

    async def chat(*a, **k):
        return json.dumps(answers.pop(0))
    monkeypatch.setattr(agent_build.models, "chat_patient", chat)
    monkeypatch.setattr(agent_build.factory, "ledger", lambda *a, **k: None)
    got = asyncio.run(agent_build.examine("t", {}, {}, str(tmp_path / "c.json")))
    assert got == [case if cheat else fixed] and not answers
