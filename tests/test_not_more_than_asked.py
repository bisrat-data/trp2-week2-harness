import asyncio
import types

import pytest

from product_template.desk import frame


@pytest.mark.parametrize("words,cents", [
    ("One dish (the soup) was missing from my box AB-12. 8.40 please.", 840), ("refund €15", 1500), ("give me 20 euros", 2000),
    ("3 x 8.40", 2520), ("the 2 soups, 4.00 and 6.00", 1000), ("EUR 1,250.00 please", 125000), ("8,40 back", 840),
    ("Two soups were missing from order 4411", None), ("two soups, 8.40 each", None), ("ordered on 2026-12-19", None), ("order AB-12.50 late", None), ("", None)])
def test_amount_the_customer_named(words, cents):
    assert frame.asked_cents(words) == cents


@pytest.mark.parametrize("words,paid", [("the soup is missing, 8.40 please", []), ("16.80 for two soups", [1680]), ("two soups missing", [1680])])
def test_frame_stops_a_refund_above_what_was_asked(tmp_path, words, paid):
    sent = []

    async def call(tool, args):
        if tool == "helpdesk_get_ticket":
            return {"data": {"status": "ok", "response": {"text": words, "ticket": {"text": ""}}}}
        sent.append(args.get("amount"))
        return {"ok": True}

    async def gather(kind, payload, read, policy):
        return await read("helpdesk_get_ticket", {"ticket_id": "T"})
    logic = types.SimpleNamespace(gather=gather, decide=lambda *a: {"actions": [{"tool": "payments_refund", "args": {"amount": 1680}}]})
    desk = frame.Desk(call, {"helpdesk_get_ticket": {"ticket_id": {}}, "payments_refund": {"amount": {}}}, logic, {}, str(tmp_path))
    answer = asyncio.run(desk.handle("ticket.created", {"ticket_id": "T"}, "", "r"))
    assert sent == paid and ("passed to a person" in answer["summary"]) == (not paid)
