"""Larkspur run 2: an outage must not turn into a storm of our own calls."""
import asyncio

import pytest

from harness import world
from harness.world import World, WorldDown

KEYS = {"mcp_url": "https://x.test", "app_token": "a", "factory_token": "f"}


def desk(monkeypatch, state):
    async def once(self, send):
        state["calls"] += 1
        state["open"] += 1
        state["most"] = max(state["most"], state["open"])
        await asyncio.sleep(0.01)
        state["open"] -= 1
        if state["down"]:
            exc = WorldDown("timeout")
            exc.answered = state.get("answered", False)
            raise exc
        return "ok"
    monkeypatch.setattr(World, "_once", once)
    monkeypatch.setattr(world, "run_folder", lambda o: "/tmp")


async def many(n):
    return await asyncio.gather(*(World(KEYS, "o", "app").request("t", None) for _ in range(n)), return_exceptions=True)


def test_one_test_call_during_an_outage_and_everyone_after_it(monkeypatch):
    state = {"calls": 0, "open": 0, "most": 0, "down": True}
    desk(monkeypatch, state)

    async def run():
        assert all(isinstance(r, WorldDown) for r in await many(80))
        assert state["calls"] <= 8 and state["most"] <= 6            # 80 tickets, not 80 calls
        before, gate = state["calls"], world.gate_for(KEYS, "app")
        await many(20)
        assert state["calls"] == before                              # pause between test calls
        gate.next_test = 0
        await many(20)
        assert state["calls"] == before + 1                          # exactly one test call
        gate.next_test, state["down"] = 0, False
        assert await World(KEYS, "o", "app").request("t", None) == "ok"
        assert await many(30) == ["ok"] * 30 and state["most"] <= 6  # open again for everyone
    asyncio.run(run())


def test_one_broken_tool_does_not_stop_the_others(monkeypatch):
    state = {"calls": 0, "open": 0, "most": 0, "down": True, "answered": True}
    desk(monkeypatch, state)

    async def run():
        await many(10)
        state["down"] = False
        assert await many(1) == ["ok"]
    asyncio.run(run())


def test_a_cancelled_test_call_does_not_block_the_gate():
    async def run():
        gate = world.Gate()
        gate.silent = 3

        async def hang():
            async with gate.turn():
                await asyncio.sleep(9)
        task = asyncio.create_task(hang())
        await asyncio.sleep(0.01)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        async with gate.turn():
            pass
        assert gate.silent == 0
    asyncio.run(run())
