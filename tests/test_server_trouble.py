"""Seen in other students' runs (19 Dec): errors that say nothing, and replies that miss the 60 s deadline."""
import asyncio
import time

import pytest
from mcp.server.mcpserver import MCPServer

from harness import front_door, relay, store, world
from tests.test_tutor_tips import serving

BLANK = {"code": 0, "message": ""}


@pytest.mark.parametrize("result,flagged,trouble", [
    (BLANK, False, True), ({"error": BLANK}, False, True), ({"error": {}}, True, True),
    ({"ok": False, "data": None, "error": BLANK, "grade": None}, False, True),
    ({"error": {"ok": False, "data": None, "error": BLANK}}, True, True),
    ({"ok": True, "data": {"status": "ok", "response": {"error": BLANK}}, "error": None}, False, True),
    ({"error": {"ok": False, "data": None, "grade": None, "error": {"code": "internal",
                "message": "the call failed; try again or ask an operator"}}}, True, True),
    ({"text": "Internal server error"}, False, True), ({"error": {"text": "Internal Server Error"}}, True, True),
    ({"ok": False, "error": {"code": "invalid_args", "message": ""}}, False, False),          # real refusals stay
    ({"ok": False, "error": {"code": "ticket_not_found", "message": "no such ticket"}}, False, False),
    ({"ok": False, "error": {"code": "exceeds_remaining", "message": "x"}}, False, False),
    ({"ok": False, "data": None, "error": {"code": "run_ended", "message": "the run has ended"}}, False, False),
    ({"ok": True, "data": {"response": {"text": "I got an Internal server error on your site"}}, "error": None}, False, False),
    ({"item": None}, False, False), ({"ok": True, "data": {}, "error": None}, False, False)])
def test_which_errors_are_server_trouble(result, flagged, trouble):
    assert world.is_server_trouble(result, flagged) == trouble


def test_empty_errors_are_retried_for_both_tokens(monkeypatch, tmp_path):
    monkeypatch.setenv("SIMHOURS_WORKDIR", str(tmp_path))
    monkeypatch.setattr(world, "wait_seconds", lambda n: 0.01)
    mcp, calls = MCPServer(name="w"), []

    @mcp.tool()
    def helpdesk_get_ticket() -> dict:
        calls.append(1)
        return {"ok": False, "error": BLANK} if len(calls) in (1, 2, 4) else {"ok": True, "error": None, "data": {"text": "hi"}}

    async def run():
        async with serving(mcp) as (_, url):
            async with world.open_world({"mcp_url": url, "factory_token": "e1"}, "o") as w:
                assert (await w.call("helpdesk_get_ticket"))["ok"] and len(calls) == 3
            async with world.open_world({"mcp_url": url, "app_token": "e2"}, "o", "app") as w:
                with pytest.raises(world.WorldDown):      # the product's desk sees a temporary failure and retries
                    await w.call("helpdesk_get_ticket")
                assert (await w.call("helpdesk_get_ticket"))["ok"]
    asyncio.run(run())


def test_old_letter_is_answered_before_its_deadline_and_finished_after(monkeypatch):
    """The letter is 2 s from its answer-by time when we pick it up, and the work takes 3 s."""
    saved, sent = {}, []
    monkeypatch.setattr(store, "get_delivery", lambda p, r: saved.get(r))
    monkeypatch.setattr(store, "save_delivery", lambda p, r, k, v, res, at: saved.__setitem__(r, res))
    monkeypatch.setattr(relay, "_replies", {})

    async def slow(product_id, request_id, *rest):
        await asyncio.sleep(1.2)
        return {"request_id": request_id, "status": "handled", "summary": "done"}
    monkeypatch.setattr(front_door, "route_to_live_version", slow)

    class Session:
        broken = 1

        async def call_tool(self, name, args):
            if name == "endpoint_reply":
                if self.broken:
                    self.broken -= 1
                    raise ConnectionError
                sent.append((time.time(), args["output"]["status"]))
            return type("R", (), {"structured_content": {"status": "accepted"}, "is_error": False, "content": []})()

    async def run():
        monkeypatch.setattr(relay, "wait_seconds", lambda n: 0.05)
        session = Session()
        monkeypatch.setitem(relay._current, "session", None)          # the line is down when the answer is ready
        answer_by = time.time() + 0.5
        item = {"message_id": "late", "kind": "call", "tool": "deliver", "deadline_ms": (answer_by + relay.REPLY_MARGIN_SECONDS) * 1000,
                "args": {"request_id": "T", "product_id": "p", "kind": "ticket.created"}}
        job = asyncio.create_task(relay.handle(session, item))
        await asyncio.sleep(0.7)
        relay._current["session"] = session                           # reconnected
        await job
        assert sent[0][1] == "deferred" and sent[0][0] < answer_by + 1
        await asyncio.sleep(1)
        assert saved["T"]["status"] == "handled"                      # the work itself was finished
    asyncio.run(run())


@pytest.mark.parametrize("kind", ["new_product", "change"])
def test_order_is_answered_before_any_work_starts(monkeypatch, kind):
    """Even work that freezes the whole program for a moment must not delay the answer."""
    events = []

    async def freezing_work(order_id):
        events.append("work")
        time.sleep(0.5)
    monkeypatch.setattr(front_door, "work_on_order", freezing_work)
    monkeypatch.setattr(front_door, "save_redacted_order", lambda *a: None)
    monkeypatch.setattr(store, "add_order_once", lambda o, p: ({"order_id": "k", "product_id": p}, True))
    monkeypatch.setattr(relay, "_replies", {})

    class Session:
        async def call_tool(self, name, args):
            await asyncio.sleep(0.2)                  # the network
            if name == "endpoint_reply":
                events.append("reply accepted")
            return type("R", (), {"structured_content": {"status": "accepted"}, "is_error": False, "content": []})()

    async def run():
        session = Session()
        monkeypatch.setitem(relay._current, "session", session)
        started = time.monotonic()
        await relay.handle(session, {"message_id": kind, "kind": "call", "tool": "submit_order",
                                     "args": {"order_id": "o", "run_id": "r", "kind": kind, "product_id": "p"}})
        assert time.monotonic() - started < 2
        await asyncio.sleep(0.1)
        assert events == ["reply accepted", "work"]
    asyncio.run(run())
