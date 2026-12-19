"""Larkspur run 3: a retry goes on from what the same request already read, but never with old money facts."""
import asyncio

from harness import live
from product_template.desk import frame


def test_a_retry_repeats_only_what_failed():
    calls, down = [], {"payments_get"}

    async def world(tool, args):
        calls.append(tool)
        if tool in down:
            return {"ok": True, "data": {"status": "error", "response": {"error": "unavailable"}}}
        return {"ok": True, "data": {"status": "ok", "response": {"seen": tool}}}

    async def ticket(request="LR-1"):
        call = live.keeps_reads("prod", request, world, frame.is_read_tool, frame.error_text)
        for tool in ("helpdesk_get_ticket", "orders_get", "payments_get"):
            answer = await call(tool, {"id": 1})
            answer["spoiled"] = True      # what the product does with its copy must not reach the memory
        await call("helpdesk_reply", {"text": "hi"})
        return answer

    async def run():
        await ticket()
        down.clear()
        calls.clear()
        await ticket()
        assert calls == ["payments_get", "helpdesk_reply"]         # reads kept, writes always sent
        calls.clear()
        await ticket()
        assert calls == ["payments_get", "helpdesk_reply"]         # money is read fresh every time
        calls.clear()
        await ticket("LR-2")
        assert len(calls) == 4                                     # another request has its own memory
        live.note_done("prod", "LR-1")
        live.note_done("prod", "LR-2")
        assert not live._reads
    asyncio.run(run())


def test_a_failed_or_old_read_is_not_kept(monkeypatch):
    calls = []

    async def world(tool, args):
        calls.append(tool)
        return {"error": "timeout"} if len(calls) == 1 else {"ok": True}

    async def run():
        call = live.keeps_reads("prod", "LR-3", world, frame.is_read_tool, frame.error_text)
        for _ in range(3):
            await call("orders_get", {"id": 1})
        assert len(calls) == 2
        monkeypatch.setattr(live, "READS_KEPT_SECONDS", -1)
        await call("orders_get", {"id": 1})
        assert len(calls) == 3
        live.note_done("prod", "LR-3")
    asyncio.run(run())
