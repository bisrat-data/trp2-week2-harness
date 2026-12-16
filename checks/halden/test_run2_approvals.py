"""Examiner checks from Halden run 2 (16 Dec, score 79): 5 approvals were requested and none was
ever paid, because no approval.decided reached the desk. The desk now also asks team chat itself."""
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, os.environ.get("PRODUCT_DIR") or str(Path(__file__).resolve().parents[2] / "product_template"))

from refund_desk import app as app_module          # noqa: E402
from refund_desk.app import RefundDesk, _decision_word  # noqa: E402
from refund_desk.mold import Policy                  # noqa: E402

app_module.RETRY_DELAYS = (0, 0, 0)

ORDER = {"order": {"id": "HO-102", "customer": "cust-102", "delivered_on": "2026-11-28", "gift": False,
                   "dispute_open": False,
                   "lines": {"L1": {"line_id": "L1", "sku": "tent", "name": "Two-person tent", "qty": 1,
                                    "paid": 42000, "list_price": 42000, "final_sale": False, "parts": [],
                                    "refunded": 0, "credited": 0, "remaining": 42000}}}}


def wrap(response):
    return {"ok": True, "data": {"status": "ok", "replayed": False, "response": response}, "error": None}


class World:
    def __init__(self, decision):
        self.decision, self.writes, self.keys = decision, [], set()

    async def __call__(self, tool, args):
        if tool == "helpdesk_get_ticket":
            return wrap({"ticket": {"id": "TK-102", "order_id": "HO-102", "customer": "cust-102",
                                    "text": "Returning the two-person tent from order HO-102. Never used."}})
        if tool == "payments_get_order":
            return wrap(ORDER)
        if tool == "helpdesk_customer_returns":
            return wrap({"count": 0})
        if tool == "teamchat_request_approval":
            self.writes.append((tool, args))
            return wrap({"approval_id": "ap_1", "ok": True, "status": "pending"})
        if tool == "teamchat_get_approval":
            return wrap({"approval_id": args.get("approval_id"), "status": self.decision})
        if args.get("idempotency_key") not in self.keys:
            self.keys.add(args.get("idempotency_key"))
            self.writes.append((tool, args))
        return wrap({"ok": True})

    def refunds(self):
        return [a["amount"] for t, a in self.writes if t in ("payments_refund_line", "payments_refund")]


def run(c):
    return asyncio.run(c)


def test_sweep_pays_an_approved_refund_once(tmp_path):
    world = World("pending")
    desk = RefundDesk(world, policy=Policy(), data_dir=str(tmp_path))
    first = run(desk.handle("ticket.created", {"ticket_id": "TK-102", "order_id": "HO-102"}, "2026-12-14T15:00:00Z", "r1"))
    assert first["status"] == "deferred" and world.refunds() == []
    assert "still pending" in run(desk.handle("approvals.sweep", {}, "", "s1"))["summary"]
    assert world.refunds() == []
    world.decision = "approved"
    run(desk.handle("approvals.sweep", {}, "", "s2"))
    run(desk.handle("approvals.sweep", {}, "", "s3"))                                   # sweep again
    run(desk.handle("approval.decided", {"approval_id": "ap_1", "decision": "approved"}, "", "w1"))  # webhook too
    assert world.refunds() == [41200]


def test_sweep_rejected_goes_to_a_person_without_money(tmp_path):
    world = World("rejected")
    desk = RefundDesk(world, policy=Policy(), data_dir=str(tmp_path))
    run(desk.handle("ticket.created", {"ticket_id": "TK-102", "order_id": "HO-102"}, "2026-12-14T15:00:00Z", "r1"))
    run(desk.handle("approvals.sweep", {}, "", "s1"))
    assert world.refunds() == []
    assert any(t.startswith("helpdesk_set") and a["status"] == "with_person" for t, a in world.writes)


def test_decision_word_shapes():
    assert _decision_word({"status": "approved"}) == "approved"
    assert _decision_word({"approval": {"decision": "Rejected"}}) == "rejected"
    assert _decision_word({"status": "pending"}) == "pending"


def test_redelivered_ticket_is_answered_once(tmp_path):
    """Halden run 3: TK-101 came again on day 2; the desk must not reply or move money a second time."""
    world = World("approved")
    desk = RefundDesk(world, policy=Policy(), data_dir=str(tmp_path))
    first = run(desk.handle("ticket.created", {"ticket_id": "TK-102", "order_id": "HO-102"}, "2026-12-14T15:00:00Z", "r1"))
    writes = len(world.writes)
    again = run(desk.handle("ticket.created", {"ticket_id": "TK-102", "order_id": "HO-102"}, "2026-12-15T15:00:00Z", "r2"))
    assert len(world.writes) == writes
    assert again["status"] == first["status"] and "already answered" in again["summary"]


def test_webhook_and_sweep_at_the_same_moment_reply_once(tmp_path):
    """Halden run 4: approval webhook retry + sweep ran together; TK-124 got two replies."""
    class NoKeyReplies(World):          # Halden's helpdesk_reply takes no idempotency key
        async def __call__(self, tool, args):
            if tool == "helpdesk_reply":
                await asyncio.sleep(0.01)
                self.writes.append((tool, args))
                return wrap({"ok": True})
            return await super().__call__(tool, args)
    world = NoKeyReplies("approved")
    desk = RefundDesk(world, policy=Policy(), data_dir=str(tmp_path))
    run(desk.handle("ticket.created", {"ticket_id": "TK-102", "order_id": "HO-102"}, "2026-12-14T15:00:00Z", "r1"))

    async def both():
        other = RefundDesk(world, policy=Policy(), data_dir=str(tmp_path))
        await asyncio.gather(desk.handle("approval.decided", {"approval_id": "ap_1", "decision": "approved"}, "", "w1"),
                             other.handle("approvals.sweep", {}, "", "s1"))
    run(both())
    replies = [a for t, a in world.writes if t == "helpdesk_reply" and "R10" in a["text"]]
    assert world.refunds() == [41200] and len(replies) == 1
