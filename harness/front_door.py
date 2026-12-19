"""Front door of the delivery harness (Factory contract v1).

Like the site office gate: every visitor (Sim Hours) comes through here.
This first version answers only `describe`. The other three tools
(submit_order, order_status, deliver) come in the next steps.

Run:  python -m harness.front_door      (listens on $PORT, default 8000)
"""

import contextvars
import hashlib
import hmac
import json
import logging
import os
import time

import asyncio
import base64

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from starlette.requests import Request
from starlette.responses import JSONResponse

from harness import store
from harness.backoff import keep

log = logging.getLogger("front_door")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

# ---------- settings (from environment variables, never hard-coded secrets) ----------
PORT = int(os.environ.get("PORT", "8000"))
# Shown ONCE by Sim Hours when you register ("whsec_..."). Empty = "setup mode" (see SimHoursGuard).
# The contract guide calls it SIMHOURS_SIGNING_SECRET; the old name still works.
SECRET = os.environ.get("SIMHOURS_SIGNING_SECRET") or os.environ.get("SIMHOURS_REGISTRATION_SECRET", "")
PUBLIC_HOST = os.environ.get("PUBLIC_HOST", "jolliness-fencing-wife.ngrok-free.dev")
REPO_URL = os.environ.get("HARNESS_REPO_URL", "https://github.com/bisrat-data/trp2-week2-harness")
MAX_AGE_SECONDS = 300  # a call more than 5 minutes off our clock is refused (replay protection)

HARNESS_NAME = "bisrat-delivery-harness"
HARNESS_VERSION = "0.1.0"

# ---------- the MCP server and its tools ----------
server = MCPServer(name=HARNESS_NAME, version=HARNESS_VERSION)


@server.tool()
def describe() -> dict:
    """Say who this harness is (Factory contract v1). Must answer within 5 s."""
    return {
        "contract_version": "1",
        "name": HARNESS_NAME,
        "version": HARNESS_VERSION,
        "repo_url": REPO_URL,
        # Filled in for real once the stage loop exists. Empty = honest "none yet".
        "harnesses": [],
        "models": [],
    }


@server.custom_route("/health", methods=["GET"])
@server.custom_route("/", methods=["GET"])
async def health(request: Request) -> JSONResponse:
    """Plain 'is the office open?' answer for health checks. Shows no secrets."""
    return JSONResponse({"status": "ok", "name": HARNESS_NAME, "version": HARNESS_VERSION,
                         "signature_check": "on" if SECRET else "SETUP MODE"})


@server.tool()
async def submit_order(
    order_id: str,
    run_id: str = "",
    kind: str = "new_product",
    client_name: str = "",
    request_text: str = "",
    world: dict | None = None,
    virtual_now: str = "",
    product_id: str | None = None,
    model_gateway: dict | None = None,
) -> dict:
    """Take an order (new_product or change). Answers within 10 s; the work runs in the background.

    Lesson from Slack (15 Dec): another student burned a graded run because his own checks rejected
    submit_order. So we accept anything with an order_id, log it (secrets hidden), and sort it out later.
    """
    world = world or {}
    save_redacted_order(order_id, {
        "order_id": order_id, "run_id": run_id, "kind": kind, "product_id": product_id,
        "client_name": client_name, "request_text": request_text, "world": world,
        "virtual_now": virtual_now, "model_gateway": model_gateway})
    order = {
        "order_id": order_id, "run_id": run_id, "kind": kind, "product_id": product_id,
        "client_name": client_name, "request_text": request_text, "world": world,
        "virtual_now": virtual_now, "model_gateway": model_gateway,
    }
    # A new product gets its id from us; a change names the product it changes.
    # The run id is part of a new product's id: Sim Hours reuses order ids across runs.
    pid = product_id if kind == "change" and product_id else f"prod-{order_id}-{(run_id or 'norun')[:8]}"
    saved, is_new = store.add_order_once(order, pid)
    if is_new:
        log.info("ORDER %s (%s) for %s accepted as %s (key %s)", order_id, kind, client_name, pid, saved["order_id"])
        keep(work_after_reply(saved["order_id"], reply_sent.get()))
    else:
        log.info("ORDER %s repeated: same order, nothing new started", order_id)
    # Same order_id -> exactly the same answer (contract check "idempotent": a different message
    # text on the repeat counted as a different answer). The log above still tells them apart.
    return {"accepted": True, "product_id": saved["product_id"], "message": f"order {order_id} accepted"}


def redact(value):
    """Copy of a structure with every token/secret/key value hidden. Safe to write to disk or logs."""
    if isinstance(value, dict):
        return {k: ("<hidden>" if any(w in k.lower() for w in ("token", "secret", "key", "password"))
                    else redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


def save_redacted_order(order_id: str, order: dict) -> None:
    """Write the order (secrets hidden) to runs/orders/<order_id>.json and the log."""
    safe = redact(order)
    folder = os.path.join(os.path.dirname(store.DB_PATH) or ".", "orders")
    os.makedirs(folder, exist_ok=True)
    name = "".join(c if c.isalnum() or c in "-_" else "_" for c in order_id)
    with open(os.path.join(folder, f"{name}.json"), "w") as f:
        json.dump(safe, f, indent=2)
    log.info("ORDER PAYLOAD (redacted): %s", json.dumps(safe)[:1500])


# The relay sets this per letter: an event that fires when Sim Hours has accepted our answer.
reply_sent: contextvars.ContextVar = contextvars.ContextVar("reply_sent", default=None)
REPLY_FIRST_SECONDS = 15   # never wait longer than this for it


async def work_after_reply(order_id: str, sent: asyncio.Event | None) -> None:
    """Answer first, work second. Contract check 19 Dec: the build started the moment the answer was ready,
    loading its code from a slow disk froze the program, and the answer left 6 s late (7.8 s of 10 s)."""
    if sent is not None:
        try:
            await asyncio.wait_for(sent.wait(), REPLY_FIRST_SECONDS)
        except asyncio.TimeoutError:
            log.warning("ORDER %s: the reply is not through yet; starting the work anyway", order_id)
    log.info("ORDER %s: work starts", order_id)
    await work_on_order(order_id)


async def work_on_order(order_id: str) -> None:
    """Background work on an order: see harness/pipeline.py."""
    from harness.pipeline import work_on_order as run_pipeline  # imported late to avoid a cycle
    await run_pipeline(order_id)


@server.tool()
def order_status(order_id: str) -> dict:
    """Where an order is now. Must answer within 5 s."""
    order = store.get_order(order_id)
    if not order:
        return {"state": "failed", "stage": "", "note": "unknown order_id"}
    # Contract guide: release is a STRING version such as "1.0.0", not an object.
    release = order["release"]
    version = release.get("version") if isinstance(release, dict) else release
    answer = {"state": order["state"], "stage": order["stage"] or "", "note": order["note"] or ""}
    if version:
        answer["release"] = str(version)
    return answer


DELIVERY_DEADLINE_SECONDS = 45  # contract allows 60 s; we answer by 45 s whatever happens
# The relay sets this per letter: the moment (time.time()) by which we must have answered. A letter can be
# old already when we pick it up (after a reconnect), so counting 45 s from pick-up is not enough.
answer_by: contextvars.ContextVar = contextvars.ContextVar("answer_by", default=None)
_delivery_locks: dict[tuple[str, str], asyncio.Lock] = {}
_running: dict[tuple[str, str], asyncio.Task] = {}


@server.tool()
async def deliver(request_id: str, product_id: str = "", kind: str = "", virtual_now: str = "",
                  payload: dict | None = None) -> dict:
    """Pass one live request to the product's live version. The same request_id twice returns
    the FIRST answer and changes nothing (exactly-once).

    Halden run 4 (16 Dec): 3 of 47 deliveries were late because the world answered slowly (calls of
    10-17 s, an outage with retries). The old code cancelled the work at 50 s, leaving it half done.
    Now the work is never cancelled: at 45 s we answer "deferred" (honest: still working), the work
    finishes in the background, and its final answer is saved for any retry of the same request_id."""
    received_at = time.time()
    key = (product_id, request_id)
    lock = _delivery_locks.setdefault(key, asyncio.Lock())
    async with lock:  # if the same request arrives twice at once, the second waits for the first
        earlier = store.get_delivery(product_id, request_id)
        if earlier:
            log.info("DELIVERY %s repeated: returning first answer", request_id)
            return earlier
        task = _running.get(key)
        if task is None:
            task = asyncio.get_running_loop().create_task(
                route_to_live_version(product_id, request_id, kind, virtual_now, payload or {}))
            _running[key] = task

            def finished(t: asyncio.Task) -> None:
                _running.pop(key, None)
                if not t.cancelled() and t.exception() is None:
                    store.save_delivery(product_id, request_id, kind, virtual_now, t.result(), received_at)
                    log.info("DELIVERY %s finished after %.1f s", request_id, time.time() - received_at)
                elif not t.cancelled():
                    log.error("DELIVERY %s failed: %r", request_id, t.exception())
            task.add_done_callback(finished)
        try:
            limit = DELIVERY_DEADLINE_SECONDS
            if answer_by.get() is not None:
                limit = max(0.05, min(limit, answer_by.get() - time.time()))
            return await asyncio.wait_for(asyncio.shield(task), timeout=limit)
        except asyncio.TimeoutError:
            from harness import live
            log.warning("DELIVERY %s still working after %.0f s: answering deferred, work continues", request_id,
                        time.time() - received_at)
            return {"request_id": request_id, "status": "deferred",
                    "served_by_version": live.live_version(product_id) or "",
                    "summary": "The world is answering slowly; this request is still being carried out "
                               "and will finish once (same request_id returns the final answer)."}


async def route_to_live_version(product_id, request_id, kind, virtual_now, payload) -> dict:
    """The traffic channel: hand the delivery to the product's live version (see harness/live.py)."""
    from harness import live  # imported late to avoid a cycle
    return await live.serve(product_id, request_id, kind, virtual_now, payload)


# ---------- signature check (the gate guard) ----------
# Sim Hours signs every call with Standard Webhooks (confirmed by the Lead Tutor on Slack, 14 Dec):
#   headers  webhook-id, webhook-timestamp (unix seconds), webhook-signature "v1,<base64 HMAC-SHA256>"
#   signed   "<webhook-id>.<webhook-timestamp>.<raw body>"
#   key      base64-decode of the part of the registration secret after "whsec_"
# There is NO bearer token on calls to us: the signature IS the authentication.
# A repeated webhook-id is a RETRY: we never act twice and we return the first answer.
# webhook-id -> the first answer we sent for it. Sim Hours re-sends the SAME webhook-id (new timestamp,
# new signature) when it retries deliver or submit_order. Rule (Lead Tutor, 15 Dec + contract guide):
# never act twice; return the first result. Kept 1 hour.
REPEAT_MEMORY_SECONDS = 3600
_answers: dict[str, dict] = {}   # id -> {"at": time, "done": asyncio.Event, "status", "headers", "body"}


def secret_key(secret: str) -> bytes:
    """Turn "whsec_<base64>" into the raw key bytes."""
    if secret.startswith("whsec_"):
        secret = secret[len("whsec_"):]
    return base64.b64decode(secret + "==")  # "==" tolerates missing padding


def signature_ok(headers: dict, raw_body: bytes, key: bytes, now: float) -> tuple[bool, str]:
    """Return (ok, reason). Checks freshness, then the signature. Does NOT check repeats."""
    msg_id = headers.get("webhook-id", "")
    ts = headers.get("webhook-timestamp", "")
    sigs = headers.get("webhook-signature", "")
    if not (msg_id and ts and sigs):
        return False, "missing webhook headers"
    try:
        t = int(ts)
    except ValueError:
        return False, "bad timestamp"
    if abs(now - t) > MAX_AGE_SECONDS:
        return False, "timestamp more than 300 s off"
    signed = f"{msg_id}.{t}.".encode() + raw_body
    expected = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
    # The header may hold several signatures separated by spaces (during a key change).
    for candidate in sigs.split(" "):
        version, _, value = candidate.partition(",")
        if version == "v1" and hmac.compare_digest(value, expected):
            return True, "ok"
    return False, "signature does not match"


def _forget_old_answers(now: float) -> None:
    for old_id, entry in list(_answers.items()):
        if now - entry["at"] > REPEAT_MEMORY_SECONDS:
            del _answers[old_id]


def _describe_call(raw_body: bytes) -> str:
    """Short summary of an MCP call for the log: method, tool, and ids. No tokens."""
    try:
        msg = json.loads(raw_body)
    except ValueError:
        return "body=not-json"
    if not isinstance(msg, dict):
        return "body=batch"
    params = msg.get("params") or {}
    args = params.get("arguments") or {}
    ids = {k: args[k] for k in ("order_id", "request_id", "product_id", "kind") if k in args}
    return f"method={msg.get('method')} tool={params.get('name', '-')} {ids}"


async def _refuse(send, reason: str):
    log.warning("REFUSED call: %s", reason)
    await send({"type": "http.response.start", "status": 401,
                "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": json.dumps({"error": "unauthorized"}).encode()})


class SimHoursGuard:
    """ASGI middleware: reads the raw body, checks the Standard Webhooks signature, then passes it on."""

    def __init__(self, app):
        self.app = app
        self.key = secret_key(SECRET) if SECRET else b""

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] == "POST" and scope["path"].startswith("/hooks/"):
            return await webhook_door(scope, receive, send)
        if scope["type"] == "http" and scope["method"] == "GET" and scope["path"].rstrip("/") == "/mcp":
            # We never push messages on a GET stream (stateless server), so say "not allowed" (MCP spec: 405).
            await send({"type": "http.response.start", "status": 405, "headers": [(b"allow", b"POST")]})
            return await send({"type": "http.response.body", "body": b""})
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)

        # Read the whole raw body (the signature is over the exact bytes).
        chunks, more = [], True
        while more:
            message = await receive()
            chunks.append(message.get("body", b""))
            more = message.get("more_body", False)
        raw_body = b"".join(chunks)

        headers = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
        # Log WHO and WHAT (never the signature or the secret), so we can study retries.
        log.info("CALL webhook-id=%s webhook-timestamp=%s %s", headers.get("webhook-id", "-"),
                 headers.get("webhook-timestamp", "-"), _describe_call(raw_body))
        msg_id = headers.get("webhook-id", "")
        if self.key:
            now = time.time()
            ok, reason = signature_ok(headers, raw_body, self.key, now)
            if not ok:
                return await _refuse(send, reason)
            _forget_old_answers(now)
            earlier = _answers.get(msg_id)
            if earlier:
                # A retry: do NOT act again. Wait if the first call is still working, then replay its answer.
                log.info("REPEAT webhook-id=%s: returning the first answer", msg_id)
                await earlier["done"].wait()
                await send({"type": "http.response.start", "status": earlier["status"],
                            "headers": earlier["headers"]})
                return await send({"type": "http.response.body", "body": earlier["body"]})
            entry = {"at": now, "done": asyncio.Event(), "status": 500, "headers": [], "body": b""}
            _answers[msg_id] = entry
        else:
            # Setup mode: before registration we do not know the secret yet.
            log.warning("SETUP MODE: no secret set, call NOT verified")
            entry = None

        # Hand the same body on to the MCP server.
        sent = False

        async def replay():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": raw_body, "more_body": False}
            return await receive()

        if entry is None:
            return await self.app(scope, replay, send)

        # Record the answer as it goes out, so a retry can get exactly the same bytes.
        async def record_and_send(message):
            if message["type"] == "http.response.start":
                entry["status"] = message["status"]
                entry["headers"] = list(message.get("headers", []))
            elif message["type"] == "http.response.body":
                entry["body"] += message.get("body", b"")
            await send(message)

        try:
            await self.app(scope, replay, record_and_send)
        except Exception:
            _answers.pop(msg_id, None)  # failed: let a retry try again
            raise
        finally:
            entry["done"].set()
        if entry["status"] >= 500:
            _answers.pop(msg_id, None)  # server error: let a retry try again


_hooks_seen: dict[str, tuple[float, bytes]] = {}   # webhook-id -> (time, first answer)


async def webhook_door(scope, receive, send):
    """HTTPS mode (sandbox): the world POSTs approval.decided etc. to release.webhook_url = <public>/hooks/<product>.
    Signed with world.webhook_secret (not the front-door secret). Retries reuse webhook-id: first answer again."""
    chunks, more = [], True
    while more:
        message = await receive()
        chunks.append(message.get("body", b""))
        more = message.get("more_body", False)
    raw_body = b"".join(chunks)
    headers = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
    msg_id, now = headers.get("webhook-id", ""), time.time()
    secrets = store.webhook_secrets()
    if not any(signature_ok(headers, raw_body, secret_key(s), now)[0] for s in secrets):
        log.warning("HOOK refused webhook-id=%s (%d secrets known)", msg_id or "-", len(secrets))
        return await _refuse(send, "webhook signature does not match")
    if msg_id in _hooks_seen:
        body = _hooks_seen[msg_id][1]
        log.info("HOOK REPEAT webhook-id=%s: first answer again", msg_id)
    else:
        from harness import relay   # same handling as a webhook letter over the relay
        try:
            event = json.loads(raw_body or b"{}")
        except ValueError:
            event = {}
        answer = await relay.webhook_to_app(event if isinstance(event, dict) else {}, msg_id)
        body = json.dumps({"received": True, "answer": answer}, default=str).encode()
        _hooks_seen[msg_id] = (now, body)
    await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": body})


def build_app():
    security = TransportSecuritySettings(
        # Sandbox (Final 2): Sim Hours reaches us by a host name we cannot know in advance; the
        # signature check still guards every call, so the host-name check is turned off there.
        enable_dns_rebinding_protection=os.environ.get("HARNESS_ANY_HOST") != "1",
        allowed_hosts=[PUBLIC_HOST, "127.0.0.1:*", "localhost:*"],
        allowed_origins=[f"https://{PUBLIC_HOST}", "http://127.0.0.1:*", "http://localhost:*"],
    )
    mcp_app = server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,   # each call stands alone: simpler, survives restarts
        json_response=True,    # plain JSON answers, no streaming
        transport_security=security,
        host="0.0.0.0",
    )
    return SimHoursGuard(mcp_app)


app = build_app()

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT)
