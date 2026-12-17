"""Halden run 4: slow world calls. The work must finish (not be cancelled) and a retry gets the final answer."""
import asyncio

from harness import front_door, store


def test_slow_delivery_answers_deferred_then_finishes(tmp_path, monkeypatch):
    monkeypatch.setattr(front_door, "DELIVERY_DEADLINE_SECONDS", 0.2)
    saved = {}
    monkeypatch.setattr(store, "get_delivery", lambda p, r: saved.get((p, r)))
    monkeypatch.setattr(store, "save_delivery", lambda p, r, k, v, res, at: saved.__setitem__((p, r), res))
    done = []

    async def slow(product_id, request_id, kind, virtual_now, payload):
        await asyncio.sleep(0.5)
        done.append(request_id)
        return {"request_id": request_id, "status": "handled", "summary": "refund"}
    monkeypatch.setattr(front_door, "route_to_live_version", slow)

    async def run():
        first = await front_door.deliver("TK-1", "p1", "ticket.created", "", {})
        assert first["status"] == "deferred"
        retry = await front_door.deliver("TK-1", "p1", "ticket.created", "", {})   # still running: waits on SAME work
        await asyncio.sleep(0.6)
        again = await front_door.deliver("TK-1", "p1", "ticket.created", "", {})
        return retry, again
    retry, again = asyncio.run(run())
    assert done == ["TK-1"]                       # carried out exactly once, not cancelled
    assert again["status"] == "handled"           # the final answer is saved for later retries
