"""Check our gate guard against the official Standard Webhooks library.

The library SIGNS (as Sim Hours would); our own code VERIFIES. If both agree, our guard
follows the standard. Run:  python -m pytest -q tests/test_guard.py
"""
import base64
import time
from datetime import datetime, timezone

from standardwebhooks.webhooks import Webhook

from harness.front_door import first_time_seen, secret_key, signature_ok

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


def test_repeated_id_refused():
    now = time.time()
    assert first_time_seen("msg_6", now)
    assert not first_time_seen("msg_6", now + 1)
