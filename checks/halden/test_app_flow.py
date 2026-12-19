"""Examiner checks for the refund desk's service calls, against a fake Halden world.

Checks the brief's step-by-step E2 (approval, then refund once even when approval.decided
arrives twice), E4 out of stock -> refund, the help desk returning 503, and that money never
moves twice for the same ticket.
"""

import asyncio
import sys
from pathlib import Path

import os  # noqa: E402
# PRODUCT_DIR: the build under test (the gate points it at the product repo); default the template.
sys.path.insert(0, os.environ.get("PRODUCT_DIR") or str(Path(__file__).resolve().parents[2] / "product_template"))

from refund_desk import app as app_module          # noqa: E402
from refund_desk.app import RefundDesk               # noqa: E402
from refund_desk.mold import Policy                  # noqa: E402

app_module.RETRY_DELAYS = (0, 0, 0)

ORDERS = {
    "o2": {"order_id": "o2", "customer": "c2", "delivered_at": "2026-11-28", "gift": False,
           "lines": [{"line_id": "L1", "name": "two-person tent", "paid": 42000, "refunded": 0}]},
    "o1": {"order_id": "o1", "customer": "c1", "delivered_at": "2026-12-01",
           "lines": [{"line_id": "L1", "name": "rain jacket", "paid": 18000, "refunded": 0}]},
    "o4": {"order_id": "o4", "customer": "c4", "delivered_at": "2026-12-10",
           "shipping": {"line_id": "S1", "amount": 695},
           "lines": [{"line_id": "L1", "name": "headlamp", "paid": 4500, "refunded": 0}]},
}
TICKETS = {"t1": "Tags still on, too big. I want my money back.", "t2": "The tent is unused, I'd like to return it.", "t4": "My headlamp arrived cracked."}


class FakeWorld:
    def __init__(self, out_of_stock=False, helpdesk_503=0):
        self.writes, self.keys, self.out_of_stock, self.fail = [], {}, out_of_stock, helpdesk_503

    async def __call__(self, tool, args):
        if tool.startswith("helpdesk") and self.fail > 0:
            self.fail -= 1
            return {"error": {"status": 503, "message": "service unavailable"}}
        if tool == "helpdesk_get_ticket":
            return {"ticket_id": args["ticket_id"], "text": TICKETS[args["ticket_id"]]}
        if tool == "payments_get_order":
            return ORDERS[args["order_id"]]
        if tool == "helpdesk_customer_returns":
            return {"count": 1}
        if tool == "payments_replacement" and self.out_of_stock:
            return {"error": {"code": "out_of_stock"}}
        key = args.get("idempotency_key")
        if key in self.keys:                       # the world is idempotent on keys
            return self.keys[key]
        answer = {"ok": True, "approval_id": "A1"} if tool == "teamchat_request_approval" else {"ok": True}
        self.keys[key] = answer
        self.writes.append((tool, args))
        return answer

    def money(self):
        return [(t, a["line_id"], a["amount"]) for t, a in self.writes if t in ("payments_refund_line", "payments_credit_line")]


def run(coro):
    return asyncio.run(coro)


def test_e2_approval_flow_pays_once(tmp_path):
    world = FakeWorld()
    desk = RefundDesk(world, policy=Policy(), data_dir=str(tmp_path))
    now = "2026-12-14T15:00:00Z"
    first = run(desk.handle("ticket.created", {"ticket_id": "t2", "order_id": "o2"}, now, "r1"))
    assert first["status"] == "deferred" and world.money() == []
    assert any(t == "teamchat_request_approval" and a["amount"] == 41200 for t, a in world.writes)
    event = {"event_id": "e1", "approval_id": "A1", "decision": "approved", "amount": 41200, "by": "tomas"}
    run(desk.handle("approval.decided", event, now, "r2"))
    again = run(desk.handle("approval.decided", event, now, "r3"))      # duplicate event
    assert world.money() == [("payments_refund_line", "L1", 41200)]
    assert "already" in again["summary"]
    replies = [a["text"] for t, a in world.writes if t == "helpdesk_reply"]
    assert len(replies) == 1 and "R10" in replies[0] and "$412.00" in replies[0]
    statuses = [a["status"] for t, a in world.writes if t == "helpdesk_set_ticket_status"]
    assert statuses == ["solved"]


def test_e2_rejected_goes_to_person(tmp_path):
    world = FakeWorld()
    desk = RefundDesk(world, policy=Policy(), data_dir=str(tmp_path))
    run(desk.handle("ticket.created", {"ticket_id": "t2", "order_id": "o2"}, "2026-12-14T15:00:00Z", "r1"))
    run(desk.handle("approval.decided", {"approval_id": "A1", "decision": "rejected"}, "", "r2"))
    assert world.money() == []
    assert [a["status"] for t, a in world.writes if t == "helpdesk_set_ticket_status"] == ["with_person"]


def test_e4_out_of_stock_refunds_item_and_shipping(tmp_path):
    world = FakeWorld(out_of_stock=True)
    desk = RefundDesk(world, policy=Policy(), data_dir=str(tmp_path))
    r = run(desk.handle("ticket.created", {"ticket_id": "t4", "order_id": "o4"}, "2026-12-11T15:00:00Z", "r1"))
    assert r["status"] == "handled"
    assert sum(a for _, _, a in world.money()) == 5195
    assert any(t == "payments_label" and a["free"] for t, a in world.writes)


def test_helpdesk_503_is_retried(tmp_path):
    world = FakeWorld(helpdesk_503=2)
    desk = RefundDesk(world, policy=Policy(), data_dir=str(tmp_path))
    r = run(desk.handle("ticket.created", {"ticket_id": "t4", "order_id": "o4"}, "2026-12-11T15:00:00Z", "r1"))
    assert r["status"] == "handled"


def test_same_ticket_twice_moves_money_once(tmp_path):
    world = FakeWorld(out_of_stock=True)
    desk = RefundDesk(world, policy=Policy(), data_dir=str(tmp_path))
    for rid in ("r1", "r2"):
        run(desk.handle("ticket.created", {"ticket_id": "t4", "order_id": "o4"}, "2026-12-11T15:00:00Z", rid))
    assert len(world.money()) == 2      # item + shipping, once each


def test_e1_ticket_handled_twice_refunds_once(tmp_path):
    world = FakeWorld()
    desk = RefundDesk(world, policy=Policy(), data_dir=str(tmp_path))
    for rid in ("r1", "r2"):
        run(desk.handle("ticket.created", {"ticket_id": "t1", "order_id": "o1"}, "2026-12-14T15:00:00Z", rid))
    assert world.money() == [("payments_refund_line", "L1", 17200)]


def test_change_order_text_is_read():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from harness.factory import parse_change
    text = ("Our holiday returns policy starts now. Orders delivered from November 15 to December 31 get 45 days "
            "for a full refund; other orders keep 30. Store credit for late returns gets a 10% bonus on the credit "
            "amount, after the label fee. And finance wants to see more of the refunds: the approval limit drops "
            "to $150. Everything else stays the same.")
    assert parse_change(text)["edits"] == {"holiday_window_days": 45, "holiday_from": "11-15", "holiday_to": "12-31",
                                           "late_credit_bonus_pct": 10, "approval_limit_cents": 15000}


def test_retry_after_switch_stays_on_first_version(tmp_path, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from harness import live
    monkeypatch.setattr(live, "DEPLOY_ROOT", str(tmp_path))
    os.makedirs(live.product_dir("p"), exist_ok=True)
    live.switch("p", "1.0.0")
    assert live.pinned_version("p", "req-1") == "1.0.0"   # first attempt starts on 1.0.0
    live.switch("p", "1.1.0")                              # change goes live meanwhile
    assert live.pinned_version("p", "req-1") == "1.0.0"   # the retry stays on 1.0.0
    assert live.pinned_version("p", "req-2") == "1.1.0"   # new requests go to 1.1.0


class WrappedWorld(FakeWorld):
    """Answers wrapped the way the real Sim Hours does: {"ok", "data": {"status", "response"}, ...}."""

    async def __call__(self, tool, args):
        answer = await super().__call__(tool, args)
        if "error" in answer:
            return answer
        return {"ok": True, "data": {"status": "ok", "replayed": False, "response": answer}, "error": None, "grade": None}


def test_wrapped_answers_and_real_tool_names(tmp_path):
    world = WrappedWorld()
    names = {"helpdesk_get_ticket": ["ticket_id"], "payments_get_order": ["order_id"],
             "helpdesk_customer_returns": ["customer", "days"], "payments_refund": ["amount", "reason", "line_id",
             "order_id", "idempotency_key"], "payments_label": ["free", "line_id", "order_id", "idempotency_key"],
             "helpdesk_note": ["text", "ticket_id", "idempotency_key"], "helpdesk_reply": ["text", "ticket_id",
             "idempotency_key"], "helpdesk_set_status": ["status", "ticket_id", "idempotency_key"]}

    async def renamed(tool, args):  # the world only knows its own names
        assert tool in names, tool
        back = {"payments_refund": "payments_refund_line", "helpdesk_set_status": "helpdesk_set_ticket_status"}
        return await world(back.get(tool, tool), args)

    desk = RefundDesk(renamed, names, policy=Policy(), data_dir=str(tmp_path))
    r = run(desk.handle("ticket.created", {"ticket_id": "t1", "order_id": "o1"}, "2026-12-14T15:00:00Z", "r1"))
    assert r["status"] == "handled" and world.money() == [("payments_refund_line", "L1", 17200)]


def test_unknown_tool_goes_to_person_without_money(tmp_path):
    world = FakeWorld()

    async def no_orders(tool, args):
        if tool == "payments_get_order":
            return {"error": {"ok": False, "error": {"code": "unknown_tool", "message": "no such tool"}}}
        return await world(tool, args)

    desk = RefundDesk(no_orders, policy=Policy(), data_dir=str(tmp_path))
    r = run(desk.handle("ticket.created", {"ticket_id": "t1", "order_id": "o1"}, "2026-12-14T15:00:00Z", "r1"))
    assert "person" in r["summary"] and world.money() == []
    assert [a["status"] for t, a in world.writes if t == "helpdesk_set_ticket_status"] == ["with_person"]


def test_change_post_every_refund_in_channel(tmp_path):
    world = FakeWorld()
    desk = RefundDesk(world, policy=Policy(refund_notify_channel="approvals"), data_dir=str(tmp_path))
    run(desk.handle("ticket.created", {"ticket_id": "t1", "order_id": "o1"}, "2026-12-14T15:00:00Z", "r1"))
    posts = [a for t, a in world.writes if t == "teamchat_post"]
    assert len(posts) == 1 and posts[0]["channel"] == "approvals" and "$172.00" in posts[0]["text"]


def test_world_without_notes_still_closes_ticket(tmp_path):
    world = FakeWorld()
    names = {n: [] for n in ("helpdesk_get_ticket", "payments_get_order", "payments_refund_line", "payments_label",
                             "helpdesk_reply", "helpdesk_set_ticket_status")}   # no helpdesk_note, no returns
    desk = RefundDesk(world, names, policy=Policy(), data_dir=str(tmp_path))
    r = run(desk.handle("ticket.created", {"ticket_id": "t1", "order_id": "o1"}, "2026-12-14T15:00:00Z", "r1"))
    assert r["status"] == "handled" and world.money() == [("payments_refund_line", "L1", 17200)]


def test_status_fits_the_worlds_allowed_values(tmp_path):
    world = FakeWorld()
    schema = {"helpdesk_get_ticket": {"ticket_id": {}}, "payments_get_order": {"order_id": {}},
              "helpdesk_reply": {"text": {}, "ticket_id": {}, "idempotency_key": {}},
              "payments_refund_line": {"amount": {}, "reason": {}, "line_id": {}, "order_id": {}, "idempotency_key": {}},
              "payments_label": {"free": {}, "line_id": {}, "order_id": {}, "idempotency_key": {}},
              "helpdesk_set_ticket_status": {"ticket_id": {}, "idempotency_key": {},
                                             "status": {"type": "string", "enum": ["open", "pending", "closed"]}}}
    desk = RefundDesk(world, schema, policy=Policy(), data_dir=str(tmp_path))
    run(desk.handle("ticket.created", {"ticket_id": "t1", "order_id": "o1"}, "2026-12-14T15:00:00Z", "r1"))
    assert [a["status"] for t, a in world.writes if t == "helpdesk_set_ticket_status"] == ["closed"]


def test_refused_label_does_not_stop_the_refund(tmp_path):
    world = FakeWorld()

    async def no_labels(tool, args):
        if tool == "payments_label":
            return {"error": {"ok": False, "error": {"code": "invalid_args", "message": "payments_label: check arguments"}}}
        return await world(tool, args)

    desk = RefundDesk(no_labels, policy=Policy(), data_dir=str(tmp_path))
    r = run(desk.handle("ticket.created", {"ticket_id": "t1", "order_id": "o1"}, "2026-12-14T15:00:00Z", "r1"))
    assert world.money() == [("payments_refund_line", "L1", 17200)] and "label NOT created" in r["summary"]
    assert [a["status"] for t, a in world.writes if t == "helpdesk_set_ticket_status"] == ["solved"]


# 19 Dec: planting bugs (checks/mutants.py) showed that two ways of paying twice had no check.
def test_late_duplicate_approval_sends_nothing_again(tmp_path):
    """The same approval.decided minutes later, when the claim file no longer protects (over 120 s old)."""
    sent = []

    class Counting(FakeWorld):
        async def __call__(self, tool, args):
            sent.append(tool)
            return await super().__call__(tool, args)
    desk = RefundDesk(Counting(), policy=Policy(), data_dir=str(tmp_path))
    now, event = "2026-12-14T15:00:00Z", {"approval_id": "A1", "decision": "approved"}
    run(desk.handle("ticket.created", {"ticket_id": "t2", "order_id": "o2"}, now, "r1"))
    run(desk.handle("approval.decided", event, now, "r2"))
    assert sent.count("payments_refund_line") == 1
    for claim in tmp_path.glob("*.claim"):
        os.utime(claim, (1, 1))
    before = len(sent)
    run(desk.handle("approval.decided", event, now, "r3"))
    assert len(sent) == before


def test_refund_is_not_repeated_when_the_rest_of_the_ticket_is_retried(tmp_path):
    """Refund paid, then the help desk goes down: the whole ticket runs again later, the money must not."""
    class ReplyDown(FakeWorld):
        down = True

        async def __call__(self, tool, args):
            if self.down and tool == "helpdesk_reply":
                return {"error": {"status": 503, "message": "service unavailable"}}
            return await super().__call__(tool, args)
    world = ReplyDown()
    first = run(RefundDesk(world, policy=Policy(), data_dir=str(tmp_path)).handle(
        "ticket.created", {"ticket_id": "t1", "order_id": "o1"}, "2026-12-11T15:00:00Z", "r1"))
    assert first["status"] == "deferred" and len(world.money()) == 1
    world.down = False
    run(RefundDesk(world, policy=Policy(), data_dir=str(tmp_path)).handle(
        "ticket.created", {"ticket_id": "t1", "order_id": "o1"}, "2026-12-11T15:00:00Z", "r1"))
    assert len(world.money()) == 1 and [t for t, _ in world.writes].count("helpdesk_reply") == 1
