"""Tutor tips of 19 Dec, tested against a real local MCP server that misbehaves on purpose:
back off on 502/503, honour Retry-After, 30 s limit per call, stop when the run ends, finish deferred work."""
import asyncio
import contextlib
import json
import socket
import time

import pytest
import uvicorn
from mcp.server.mcpserver import MCPServer

from harness import backoff, front_door, live, relay, store, world


class Flaky:
    """Wraps the MCP app: the next requests get the statuses in self.bad; self.drop cuts the line."""

    def __init__(self, app):
        self.app, self.bad, self.retry_after, self.always, self.drop, self.hits = app, [], None, None, 0, []

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] == "POST":
            self.hits.append(time.monotonic())
            if self.drop:
                self.drop -= 1
                raise RuntimeError("line cut")
            status = self.always or (self.bad.pop(0) if self.bad else None)
            if status:
                headers = [(b"retry-after", self.retry_after)] if self.retry_after else []
                await send({"type": "http.response.start", "status": status, "headers": headers})
                return await send({"type": "http.response.body", "body": b"bad gateway"})
        await self.app(scope, receive, send)


@contextlib.asynccontextmanager
async def serving(mcp):
    flaky = Flaky(mcp.streamable_http_app(json_response=True))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(flaky, host="127.0.0.1", port=port, log_level="critical"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.02)
    try:
        yield flaky, f"http://127.0.0.1:{port}/mcp"
    finally:
        server.should_exit = server.force_exit = True
        await asyncio.wait({task}, timeout=5)


def world_server():
    mcp, seen = MCPServer(name="w"), []

    @mcp.tool()
    def view() -> dict:
        seen.append("view")
        return {"ok": True, "data": {"n": len(seen)}, "error": None}

    @mcp.tool()
    async def slow_once() -> dict:
        seen.append("slow")
        if seen.count("slow") == 1:
            await asyncio.sleep(3)
        return {"ok": True, "error": None}

    @mcp.tool()
    def ended() -> dict:
        seen.append("ended")
        return {"ok": False, "data": None, "error": {"code": "run_ended", "message": "the run has ended"}}
    return mcp, seen


@pytest.fixture(autouse=True)
def quick(monkeypatch, tmp_path):
    monkeypatch.setenv("SIMHOURS_WORKDIR", str(tmp_path))
    for module in (world, relay):
        monkeypatch.setattr(module, "wait_seconds", lambda n: 0.02)
    world._closed.clear()


def test_waits_grow_to_30_s_and_retry_after_is_read():
    for n, low in enumerate((1, 2, 4, 8, 16, 30, 30), start=1):
        assert all(low <= backoff.wait_seconds(n) <= min(30, low * 1.25) for _ in range(50))
    assert backoff.retry_after_seconds("7") == 7
    assert backoff.retry_after_seconds("nonsense") == backoff.retry_after_seconds(None) == 0


def test_factory_call_survives_502_dropped_line_and_hanging_call(monkeypatch):
    async def run():
        mcp, seen = world_server()
        async with serving(mcp) as (flaky, url):
            async with world.open_world({"mcp_url": url, "factory_token": "t1"}, "o1") as w:
                flaky.bad = [502, 503]                       # even the first connection fails twice
                assert (await w.call("view"))["ok"]
                flaky.bad = [502]
                assert (await w.call("view"))["ok"]
                flaky.drop = 1                               # the old code lost the whole order here
                assert (await w.call("view"))["ok"]
                monkeypatch.setattr(world, "CALL_SECONDS", 0.5)
                started = time.monotonic()
                assert (await w.call("slow_once"))["ok"]     # first try hangs 3 s; cut at 0.5 s; tried again
                assert time.monotonic() - started < 2.5
                assert seen.count("slow") == 2
    asyncio.run(run())


def test_retry_after_is_respected():
    async def run():
        mcp, _ = world_server()
        async with serving(mcp) as (flaky, url):
            async with world.open_world({"mcp_url": url, "factory_token": "t2"}, "o2") as w:
                await w.call("view")
                flaky.bad, flaky.retry_after, flaky.hits = [503], b"1", []
                assert (await w.call("view"))["ok"]
                assert flaky.hits[1] - flaky.hits[0] >= 0.95
    asyncio.run(run())


def test_no_more_calls_after_run_ended_or_401():
    async def run():
        mcp, _ = world_server()
        async with serving(mcp) as (flaky, url):
            for token, role in (("t3", "factory"), ("t4", "app")):
                details = {"mcp_url": url, f"{role}_token": token}
                async with world.open_world(details, "o3", role) as w:
                    if role == "factory":
                        assert world.is_error(await w.call("ended"))
                    else:
                        flaky.always = 401
                        with pytest.raises(world.RunClosed):
                            await w.call("view")
                    assert world.is_closed(details, role)
                    hits = len(flaky.hits)
                    with pytest.raises(world.RunClosed):
                        await w.call("view")
                    assert len(flaky.hits) == hits           # nothing was sent
    asyncio.run(run())


def test_customer_words_cannot_close_a_run():
    assert not world.says_run_ended({"ok": True, "data": {"error": {"code": "run_ended"}}, "error": None})
    assert not world.says_run_ended({"ok": False, "error": {"code": "invalid_args", "message": "run_ended"}})


def desk_for(monkeypatch, tmp_path, answers):
    """live.serve with a pretend desk that gives these answers in turn (an exception is raised)."""
    monkeypatch.setattr(live, "DEPLOY_ROOT", str(tmp_path / "deploy"))
    monkeypatch.setattr(live, "RETRY_WAITS", (0.01, 0.01, 0.01))
    monkeypatch.setattr(live, "world_for", lambda p: {"app_token": "t5"})
    (tmp_path / "deploy" / "p" / "data").mkdir(parents=True)
    (tmp_path / "deploy" / "p" / "LIVE").write_text("1.0.0")
    served = []

    async def run_on_version(product_id, version, w, request_id, *rest):
        served.append(request_id)
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a
    monkeypatch.setattr(live, "run_on_version", run_on_version)
    return served, tmp_path / "deploy" / "p" / "data" / "open"


def test_delivery_without_connection_is_finished_later(monkeypatch, tmp_path):
    served, notes = desk_for(monkeypatch, tmp_path, [world.WorldDown("x"), {"status": "deferred", "retry_later": True},
                                                     {"status": "handled", "summary": "done"}])

    async def run():
        first = await live.serve("p", "TK-1", "ticket.created", "", {})
        assert first["status"] == "deferred" and len(list(notes.iterdir())) == 1
        await backoff.finish_background()
    asyncio.run(run())
    assert served == ["TK-1"] * 3 and not list(notes.iterdir())


def test_restart_finishes_deliveries_in_hand(monkeypatch, tmp_path):
    served, notes = desk_for(monkeypatch, tmp_path, [{"status": "handled", "summary": "done"}])
    live.note_open("p", "1.0.0", "TK-2", "ticket.created", "", {})
    live.note_open("p", "1.0.0", "TK-old", "ticket.created", "", {})
    old = json.loads((notes / "TK-old.json").read_text())
    (notes / "TK-old.json").write_text(json.dumps({**old, "at": time.time() - 10 * 3600}))

    async def run():
        assert live.resume_open_deliveries() == 1
        await backoff.finish_background()
    asyncio.run(run())
    assert served == ["TK-2"] and not (notes / "TK-2.json").exists()


def test_submit_order_answers_at_once_and_builds_in_background(monkeypatch):
    started, release = [], asyncio.Event()

    async def long_build(order_id):
        started.append(order_id)
        await release.wait()
    monkeypatch.setattr(front_door, "work_on_order", long_build)
    monkeypatch.setattr(front_door, "save_redacted_order", lambda *a: None)
    monkeypatch.setattr(store, "add_order_once", lambda o, p: ({"order_id": "k", "product_id": p}, True))

    async def run():
        t = time.monotonic()
        assert (await front_door.submit_order("o9", "r9"))["accepted"]
        assert time.monotonic() - t < 1
        await asyncio.sleep(0.05)
        assert started == ["k"]
        release.set()
        await backoff.finish_background()
    asyncio.run(run())


def relay_server():
    mcp, letters, replies = MCPServer(name="r"), [{"message_id": "h1", "kind": "health"}], []

    @mcp.tool()
    async def endpoint_inbox_next(wait_s: int = 1) -> dict:
        await asyncio.sleep(0.02)
        return {"item": letters.pop(0) if letters else None}

    @mcp.tool()
    def endpoint_inbox_ack(message_id: str) -> dict:
        return {"acked": True}

    @mcp.tool()
    def endpoint_reply(message_id: str, output: dict | None = None, error: dict | None = None) -> dict:
        replies.append(message_id)
        return {"status": "accepted"}
    return mcp, letters, replies


def test_relay_rides_out_502_and_stops_when_key_is_refused(monkeypatch):
    monkeypatch.setattr(relay, "RELAY_KEY", "test")
    monkeypatch.setattr(relay, "_watch", backoff.HttpWatch())
    monkeypatch.setattr(relay, "KEY_REFUSED_SECONDS", 0.3)
    monkeypatch.setattr(relay, "_replies", {})

    async def until(check):
        async with asyncio.timeout(10):
            while not check():
                await asyncio.sleep(0.02)

    async def run():
        mcp, letters, replies = relay_server()
        async with serving(mcp) as (flaky, url):
            monkeypatch.setattr(relay, "RELAY_URL", url)
            flaky.bad = [502, 502]
            job = asyncio.create_task(relay.main())
            await until(lambda: replies == ["h1"])
            flaky.bad = [502] * 8
            letters.append({"message_id": "h2", "kind": "health"})
            await until(lambda: replies == ["h1", "h2"])
            flaky.drop = 2
            letters.append({"message_id": "h3", "kind": "health"})
            await until(lambda: "h3" in replies)
            flaky.always = 401
            await asyncio.wait_for(job, 10)                  # main() returns: polling has stopped
            hits = len(flaky.hits)
            await asyncio.sleep(0.2)
            assert len(flaky.hits) == hits
    asyncio.run(run())
