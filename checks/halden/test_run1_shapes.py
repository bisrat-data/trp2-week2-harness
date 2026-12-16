"""Examiner checks from Halden run 1 (16 Dec, score 59): the real world's answer shapes.

Each case below is copied from evidence/halden-run-1/orders-work/*/world-calls.jsonl.
"""
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, os.environ.get("PRODUCT_DIR") or str(Path(__file__).resolve().parents[2] / "product_template"))

from refund_desk import app as app_module          # noqa: E402
from refund_desk.app import RefundDesk, _error_text  # noqa: E402
from refund_desk.facts import read_facts             # noqa: E402
from refund_desk.mold import Policy                  # noqa: E402
from refund_desk.orders import parse_order           # noqa: E402
from refund_desk.rules import decide                 # noqa: E402

app_module.RETRY_DELAYS = (0, 0, 0)

HO_127 = {"order": {"id": "HO-127", "customer": "cust-127", "email": "zoe.dunn@example.com",
                    "delivered_on": "2026-12-13", "gift": False, "dispute_open": False,
                    "lines": {"L1": {"line_id": "L1", "sku": "tent-stakes", "name": "Tent stakes", "qty": 1,
                                     "paid": 3000, "list_price": 3000, "final_sale": False, "parts": [],
                                     "refunded": 0, "credited": 0, "remaining": 3000},
                              "SHIP": {"line_id": "SHIP", "sku": "shipping", "name": "Shipping", "qty": 1,
                                       "paid": 595, "list_price": 595, "final_sale": False, "parts": [],
                                       "refunded": 0, "credited": 0, "remaining": 595}}}}
HO_109 = {"order": {"id": "HO-109", "customer": "cust-109", "delivered_on": "2026-12-02", "gift": False,
                    "dispute_open": False,
                    "lines": {"L1": {"line_id": "L1", "sku": "cook-kit", "name": "Cook kit", "qty": 1,
                                     "paid": 12000, "list_price": 14000, "final_sale": False,
                                     "parts": [{"part_id": "pot", "name": "Pot", "list_price": 8000},
                                               {"part_id": "pan", "name": "Pan", "list_price": 6000}],
                                     "refunded": 0, "credited": 0, "remaining": 12000}}}}
OUTAGE = {"ok": True, "data": {"status": "unavailable", "replayed": False,
                               "response": {"error": "service_unavailable", "status": 503},
                               "tool": "helpdesk_get_ticket"}, "error": None, "grade": None}


def test_lines_keyed_by_id_and_shipping_is_a_line():
    order = parse_order(HO_127)
    assert [ln.line_id for ln in order.lines] == ["L1"]          # SHIP is not a product line
    assert order.lines[0].remaining == 3000
    assert order.shipping_line_id == "SHIP" and order.shipping_fee == 595


def test_every_money_action_names_a_real_line():
    order = parse_order(HO_127)
    d = decide(Policy(), order, read_facts("Returning the tent stakes from HO-127, unused."),
               "2026-12-14T15:00:00Z")
    assert d.outcome == "refund" and all(a.line_id for a in d.actions)


def test_outage_inside_ok_true_is_an_error():
    assert "unavailable" in _error_text(OUTAGE)
    ok = {"ok": True, "data": {"status": "ok", "response": {"order": {}}}, "error": None}
    assert _error_text(ok) == ""


def test_outage_defers_instead_of_deciding_on_empty_text(tmp_path):
    async def world(tool, args):
        return OUTAGE
    desk = RefundDesk(world, policy=Policy(), data_dir=str(tmp_path))
    out = asyncio.run(desk.handle("ticket.created", {"ticket_id": "TK-122", "order_id": "HO-122"},
                                  "2026-12-14T19:00:00Z", "r1"))
    assert out["status"] == "deferred"


def test_wrong_size_is_the_customers_choice_not_our_error():
    assert not read_facts("Returning the hiking socks from HO-131, unused, wrong size.").wrong_item
    assert read_facts("You sent me the wrong size, I ordered a medium.").wrong_item


def test_keeping_one_kit_part_returns_the_other():
    order = parse_order(HO_109)
    d = decide(Policy(), order, read_facts("I'm sending back the pan from the cook kit (HO-109), never used. "
                                           "Keeping the pot."), "2026-12-14T15:00:00Z")
    refund = [a for a in d.actions if a.kind == "refund"][0]
    assert "R12" in d.rules and refund.amount == 5143 - Policy().label_fee_cents   # 12000 x 6000/14000


def test_damage_words_seen_in_run1_are_defects():
    assert read_facts("The tent stakes from HO-127 arrived bent, half of them are unusable.").defective
    assert read_facts("The clearance wool socks from HO-130 got a hole on the first short walk.").defective
