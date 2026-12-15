"""Check our gate guard against the official Standard Webhooks library.

The library SIGNS (as Sim Hours would); our own code VERIFIES. If both agree, our guard
follows the standard. Run:  python -m pytest -q tests/test_guard.py
"""
import base64
import time
from datetime import datetime, timezone

from standardwebhooks.webhooks import Webhook

import asyncio

import httpx2 as httpx

from harness.front_door import SimHoursGuard, secret_key, signature_ok

SECRET = "whsec_" + base64.b64encode(b"test-key-not-a-real-secret-123456").decode()
BODY = b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"describe","arguments":{}}}'


def signed_headers(msg_id: str, when: float, body: bytes = BODY) -> dict:
    sig = Webhook(SECRET).sign(msg_id, datetime.fromtimestamp(when, tz=timezone.utc), body)
    return {"webhook-id": msg_id, "webhook-timestamp": str(int(when)), "webhook-signature": sig}


def test_good_call_passes():
    now = time.time()
    assert signature_ok(signed_headers("msg_1", now), BODY, secret_key(SECRET), now) == (True, "ok")


def test_changed_body_fails():
    now = time.time()
    ok, _ = signature_ok(signed_headers("msg_2", now), BODY + b" ", secret_key(SECRET), now)
    assert not ok


def test_wrong_secret_fails():
    now = time.time()
    other = secret_key("whsec_" + base64.b64encode(b"another-key").decode())
    ok, _ = signature_ok(signed_headers("msg_3", now), BODY, other, now)
    assert not ok


def test_old_timestamp_fails():
    now = time.time()
    ok, reason = signature_ok(signed_headers("msg_4", now - 301), BODY, secret_key(SECRET), now)
    assert not ok and "300" in reason


def test_missing_headers_fail():
    ok, _ = signature_ok({}, BODY, secret_key(SECRET), time.time())
    assert not ok


def test_second_of_two_signatures_passes():
    now = time.time()
    h = signed_headers("msg_5", now)
    h["webhook-signature"] = "v1,AAAA " + h["webhook-signature"]  # old key first, current key second
    assert signature_ok(h, BODY, secret_key(SECRET), now)[0]


class CountingApp:
    """Stand-in for the MCP server: counts how often it is really called."""

    def __init__(self):
        self.calls = 0

    async def __call__(self, scope, receive, send):
        self.calls += 1
        await asyncio.sleep(0.2)  # pretend to work, so a retry can arrive meanwhile
        body = f'{{"answer": {self.calls}}}'.encode()
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
        await send({"type": "http.response.body", "body": body})


def make_guard():
    inner = CountingApp()
    guard = SimHoursGuard(inner)
    guard.key = secret_key(SECRET)
    return inner, httpx.AsyncClient(transport=httpx.ASGITransport(app=guard), base_url="http://test")


def test_retry_with_same_id_returns_first_answer_and_acts_once():
    async def run():
        inner, client = make_guard()
        first = await client.post("/mcp", content=BODY, headers=signed_headers("msg_r1", time.time()))
        # Retry: same webhook-id, new timestamp and signature (as the contract guide says).
        retry = await client.post("/mcp", content=BODY, headers=signed_headers("msg_r1", time.time() + 2))
        assert first.status_code == retry.status_code == 200
        assert first.content == retry.content
        assert inner.calls == 1
    asyncio.run(run())


def test_retry_arriving_while_first_still_working_waits_and_acts_once():
    async def run():
        inner, client = make_guard()
        a, b = await asyncio.gather(
            client.post("/mcp", content=BODY, headers=signed_headers("msg_r2", time.time())),
            client.post("/mcp", content=BODY, headers=signed_headers("msg_r2", time.time() + 1)),
        )
        assert a.content == b.content and inner.calls == 1
    asyncio.run(run())


def test_new_id_is_a_new_call():
    async def run():
        inner, client = make_guard()
        await client.post("/mcp", content=BODY, headers=signed_headers("msg_r3", time.time()))
        await client.post("/mcp", content=BODY, headers=signed_headers("msg_r4", time.time()))
        assert inner.calls == 2
    asyncio.run(run())


def test_unsigned_call_refused_and_not_acted_on():
    async def run():
        inner, client = make_guard()
        r = await client.post("/mcp", content=BODY)
        assert r.status_code == 401 and inner.calls == 0
    asyncio.run(run())
