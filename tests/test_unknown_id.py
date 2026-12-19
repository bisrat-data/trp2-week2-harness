"""Larkspur run 7: the client's system answered "subscription_unknown"; the frame only knew "unknown_subscription",
took it for a fault and passed every ticket to a person."""
import asyncio

import pytest

from product_template.desk import frame


def ask(tmp_path, error):
    async def call(tool, args):
        return {"ok": True, "data": {"status": "error", "response": {"error": error}}}
    desk = frame.Desk(call, {"orders_get_subscription": {"subscription_id": {}}}, None, {}, str(tmp_path))
    return asyncio.run(desk.read("orders_get_subscription", {"subscription_id": "S-1"}))


@pytest.mark.parametrize("error", ["subscription_unknown", "unknown_subscription", "order not found", "customer is unknown"])
def test_an_unknown_id_is_an_empty_answer(tmp_path, error):
    assert ask(tmp_path, error) == {}


@pytest.mark.parametrize("error", ["not_allowed", "invalid_args", "unknown error"])
def test_a_real_refusal_still_stops_the_work(tmp_path, error):
    with pytest.raises(frame.Refused):
        ask(tmp_path, error)
