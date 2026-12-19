"""Relay transport: the harness phones OUT to Sim Hours and collects its post.

Construction picture: instead of Sim Hours knocking on our gate (HTTPS + ngrok), our clerk
walks to the Sim Hours post office, picks up each letter (endpoint_inbox_next), signs for it
(endpoint_inbox_ack), does the work, and posts the answer back (endpoint_reply).
No public address, no tunnel. The contract guide recommends it for laptops.

Over the relay nothing is signed: the relay key itself proves we talk to Sim Hours.

Run:  SIMHOURS_RELAY_KEY must be set (hidden entry), then  python -m harness.relay
"""

import asyncio
import json
import logging
import os
import time
from datetime import datetime

import httpx2 as httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError

from harness import front_door
from harness.backoff import HttpWatch, finish_background, wait_seconds
from harness.front_door import redact
from harness.world import is_server_trouble

log = logging.getLogger("relay")

RELAY_URL = os.environ.get("SIMHOURS_RELAY_URL", "https://simhours.10academy.org/api/mcp/relay")
RELAY_KEY = os.environ.get("SIMHOURS_RELAY_KEY", "")
# Short polls. Contract check lesson (15 Dec): with wait_s=20 a lone health letter could sit
# unseen for many seconds (describe must answer within 5 s). With 4 clerks polling with wait_s=1,
# a new letter is picked up within about a second. Rate: ~4 polls/s = ~240/min (limit 600/min).
WAIT_SECONDS = 1
IDLE_PAUSE = 0.25  # small breather between empty polls

# The same four tools the HTTPS front door serves. One brain, two doors.
TOOLS = {
    "describe": front_door.describe,
    "submit_order": front_door.submit_order,
    "order_status": front_door.order_status,
    "deliver": front_door.deliver,
}

_replies: dict[str, dict] = {}  # message_id -> reply we sent (a re-offered letter gets the same answer)


def as_dict(result) -> dict:
    """Turn an MCP tool result into a plain dict."""
    if getattr(result, "structured_content", None):
        return result.structured_content
    for part in result.content or []:
        text = getattr(part, "text", None)
        if text:
            try:
                return json.loads(text)
            except ValueError:
                return {"text": text}
    return {}


def find_call(item: dict) -> tuple[str, dict]:
    """Find the tool name and arguments in a 'call' item. The guide does not show the item's exact
    field names, so we accept the common spellings and log the item's keys the first time."""
    body = item.get("call") or item.get("request") or item.get("payload") or item
    name = body.get("tool") or body.get("name") or body.get("method") or ""
    if name.startswith("tools/"):  # a raw JSON-RPC message
        params = body.get("params") or {}
        name, args = params.get("name", ""), params.get("arguments") or {}
        return name, args
    args = body.get("arguments") or body.get("args") or body.get("input") or body.get("params") or {}
    return name, args


async def run_tool(name: str, args: dict) -> dict:
    fn = TOOLS.get(name)
    if fn is None:
        raise KeyError(f"unknown tool {name!r}")
    result = fn(**args)
    if asyncio.iscoroutine(result):
        result = await result
    return result


def age_ms(item: dict) -> str:
    """How long ago Sim Hours sent this letter, and its deadline. Real letters (seen 15 Dec) carry
    keys: args, deadline, deadline_ms, delivery, kind, message_id, run_id, sent_at, tool."""
    sent = item.get("sent_wall_ms", item.get("sent_at"))
    try:
        if isinstance(sent, (int, float)):
            sent_ms = sent if sent > 1e12 else sent * 1000
        else:
            sent_ms = datetime.fromisoformat(str(sent).replace("Z", "+00:00")).timestamp() * 1000
        age = f"{int(time.time() * 1000 - sent_ms)} ms"
    except (TypeError, ValueError):
        age = "?"
    return f"{age} (deadline_ms={item.get('deadline_ms', '?')})"


async def handle(session: ClientSession, item: dict) -> None:
    message_id = item.get("message_id") or item.get("id")
    kind = item.get("kind", "")
    log.info("PICKED message_id=%s kind=%s age=%s", message_id, kind, age_ms(item))
    # Sign for the letter (unsigned letters are offered again after 30 s) WHILE we work on it, not
    # before: on 16 Dec 12:50 one ack took 4.4 s and the health answer missed its 5 s deadline.
    ack = asyncio.create_task(_ack(session, message_id))
    sent = asyncio.Event()
    front_door.reply_sent.set(sent)
    log.info("LETTER message_id=%s kind=%s keys=%s", message_id, kind, sorted(item.keys()))
    if message_id in _replies:
        reply = _replies[message_id]
    else:
        try:
            if kind == "health":
                reply = {"output": front_door.describe()}
            elif kind == "probe":
                reply = {"output": {"ok": True}}
            elif kind == "webhook":
                # World events. The brief sends approval.decided as a deliver call; in case it also
                # arrives here as a webhook letter, pass it to the live app (paying twice is
                # impossible: the app marks each approval done, and money calls carry fixed keys).
                log.info("WEBHOOK (redacted): %s", json.dumps(redact(item))[:1500])
                reply = {"output": await webhook_to_app(item, message_id)}
            elif kind == "call" and find_call(item)[0] not in TOOLS and find_envelope(item):
                log.info("WEBHOOK-AS-CALL (redacted): %s", json.dumps(redact(item))[:1500])
                reply = {"output": await webhook_to_app(item, message_id)}
            else:  # "call"
                name, args = find_call(item)
                log.info("CALL tool=%s ids=%s", name,
                         {k: args.get(k) for k in ("order_id", "request_id", "product_id", "kind") if k in args})
                deadline = item.get("deadline_ms")
                if isinstance(deadline, (int, float)) and deadline > 1e12:   # real letters: epoch milliseconds
                    front_door.answer_by.set(deadline / 1000 - REPLY_MARGIN_SECONDS)
                reply = {"output": await run_tool(name, args)}
        except Exception as exc:  # report, never crash the post-office loop
            log.exception("letter %s failed", message_id)
            reply = {"error": {"code": type(exc).__name__, "message": str(exc)[:500]}}
        _replies[message_id] = reply
    started = time.monotonic()
    try:
        answer = await send_reply(session, message_id, reply)
    finally:
        sent.set()   # an order's background work waits for this
    log.info("REPLIED message_id=%s -> %s age=%s (reply call %.0f ms)", message_id, as_dict(answer).get("status"),
             age_ms(item), (time.monotonic() - started) * 1000)
    await ack


async def _ack(session: ClientSession, message_id: str) -> None:
    started = time.monotonic()
    try:
        await asyncio.wait_for(session.call_tool("endpoint_inbox_ack", {"message_id": message_id}), timeout=CALL_TIMEOUT)
    except Exception as exc:  # a late ack only means the letter may be offered again; our reply cache handles that
        log.warning("ack %s failed: %s", message_id, type(exc).__name__)
        return
    ms = (time.monotonic() - started) * 1000
    (log.warning if ms > 1500 else log.debug)("ack %s took %.0f ms", message_id, ms)


# The connection can drop while a long letter (a delivery) is being worked on. The finished answer
# must then go out on the NEW connection, not be lost with the old one. _current holds the latest.
_current: dict = {"session": None}
REPLY_TRY_SECONDS = 60
REPLY_MARGIN_SECONDS = 18   # the answer is ready this long before the deadline: room for two or three tries
REPLY_CALL_SECONDS = 8      # one try; replies took up to 6.1 s on 19 Dec
REPLY_MAX_WAIT = 3          # replies have a deadline, so they do not wait up to 30 s between tries
_unsent: set = set()        # letters whose answer is ready but not delivered yet


async def send_reply(session: ClientSession, message_id: str, reply: dict):
    deadline = asyncio.get_running_loop().time() + REPLY_TRY_SECONDS
    last, failures = None, 0
    _unsent.add(message_id)
    try:
        while asyncio.get_running_loop().time() < deadline:
            use = _current["session"]
            if use is None:   # reconnecting: the old line is dead, wait for the new one
                last = last or "no connection"
                await asyncio.sleep(0.2)
                continue
            try:
                answer = await asyncio.wait_for(use.call_tool("endpoint_reply", {"message_id": message_id, **reply}),
                                                timeout=REPLY_CALL_SECONDS)
                if is_server_trouble(as_dict(answer), bool(getattr(answer, "is_error", False))):
                    raise RuntimeError("server error without a reason")
                return answer
            except Exception as exc:
                last, failures = exc, failures + 1
                log.warning("reply %s failed (%s); retrying on the newest connection", message_id, type(exc).__name__)
                await asyncio.sleep(min(REPLY_MAX_WAIT, wait_seconds(failures)))
                await _watch.respect_retry_after()
    finally:
        _unsent.discard(message_id)
    raise RuntimeError(f"could not reply to {message_id}: {last}")


def find_envelope(item, depth: int = 0) -> dict:
    """The world's webhook envelope {"type", "timestamp", "data"} may sit at the top of the letter or
    anywhere inside it, possibly as JSON text. Search the whole letter (breadth first) for the first
    dict whose "type" (or "event"/"event_type") looks like "approval.decided"."""
    # Real letter (run 3, 16 Dec): {"kind": "webhook", "type": "refund.settled", ...,
    #   "body": {"data": {...}, "type": "refund.settled", "timestamp": ...}}
    # The letter itself has a "type" but no "data", so prefer a match that carries "data".
    queue, first = [item], {}
    while queue and depth < 400:
        depth += 1
        c = queue.pop(0)
        if isinstance(c, str) and c[:1] in "{[":
            try:
                c = json.loads(c)
            except ValueError:
                continue
        if isinstance(c, dict):
            for key in ("type", "event", "event_type"):
                value = c.get(key)
                if isinstance(value, str) and "." in value:
                    if isinstance(c.get("data"), dict):
                        return {**c, "type": value}
                    first = first or {**c, "type": value}
            queue += list(c.values())
        elif isinstance(c, list):
            queue += c
    return first


async def webhook_to_app(item: dict, message_id: str) -> dict:
    from harness import live
    event = find_envelope(item)
    event_type = str(event.get("type", ""))
    product_id = live.newest_product()
    data = event.get("data") if isinstance(event.get("data"), dict) else event
    if event_type != "approval.decided" and "approval_id" in data and "decision" in data:
        event_type = "approval.decided"   # shape we did not expect, but clearly a decision
    log.info("WEBHOOK type=%s product=%s data=%s", event_type or "?", product_id, json.dumps(redact(data))[:400])
    if event_type != "approval.decided" or not product_id:
        return {"received": True, "note": f"logged only ({event_type or 'unknown type'})"}
    event_id = data.get("event_id") or event.get("id") or item.get("webhook_id") or message_id
    return await live.serve(product_id, f"webhook-{event_id}", "approval.decided",
                            str(event.get("timestamp", "")), data)


POLLERS = 4  # guide: max 4 concurrent polls
SWEEP_SECONDS = 30


async def approvals_sweeper() -> None:
    """Every 30 s: if the live product is waiting on an approval, ask team chat for its decision.
    Halden run 2: 5 approvals were requested and none was paid, because no approval.decided letter
    ever reached the desk. This does not depend on the webhook arriving."""
    from harness import live
    from harness.world import is_closed
    while True:
        await asyncio.sleep(SWEEP_SECONDS)
        try:
            product_id = live.newest_product()
            if product_id and is_closed(live.world_for(product_id) or {}):
                continue   # the run has ended: nothing more to ask
            if product_id and live.has_waiting_approvals(product_id):
                answer = await live.serve(product_id, f"sweep-{int(time.time())}", "approvals.sweep", "", {})
                log.info("SWEEP %s: %s", product_id, answer.get("summary", "")[:300])
        except Exception:
            log.exception("approvals sweep failed (will try again)")


CALL_TIMEOUT = 20      # one poll asks Sim Hours to wait 1 s; 20 s without an answer means the line is dead
STALE_SECONDS = 45     # no successful poll by ANY clerk for this long -> drop the connection and dial again
_health = {"last_ok": time.monotonic(), "polls": 0, "polls_total": 0}
_watch = HttpWatch()      # HTTP statuses and Retry-After of the relay
LINE_DEAD_SECONDS = 10    # a poll timed out AND no clerk had an answer for this long -> dial again now
KEY_REFUSED_LIMIT = 5     # only 401s, at least this many and for at least KEY_REFUSED_SECONDS
KEY_REFUSED_SECONDS = 120 # -> the relay key is really not accepted: stop polling


class KeyRefused(Exception):
    pass


async def poll_forever(session: ClientSession, clerk: int) -> None:
    """One clerk: ask for the next letter, hand it to a background worker, ask again at once.
    A 502/503 answer: this clerk waits 1, 2, 4 ... 30 s and asks again on the same connection.
    A poll that hangs while the other clerks are silent too means a dead line (for example after the
    laptop idled): raise, which makes main() reconnect instead of waiting forever."""
    await asyncio.sleep(clerk * 0.3)  # stagger the clerks so their polls do not all line up
    failures = 0
    while True:
        await _watch.respect_retry_after()
        try:
            raw = await asyncio.wait_for(
                session.call_tool("endpoint_inbox_next", {"wait_s": WAIT_SECONDS}), timeout=CALL_TIMEOUT)
            got = as_dict(raw)
            if is_server_trouble(got, bool(getattr(raw, "is_error", False))):
                failures += 1
                log.warning("clerk %d: poll answered with an empty server error; waiting", clerk)
                await asyncio.sleep(wait_seconds(failures))
                continue
        except (asyncio.TimeoutError, MCPError) as exc:
            if _watch.refused(KEY_REFUSED_LIMIT, KEY_REFUSED_SECONDS):
                raise KeyRefused from exc
            if isinstance(exc, MCPError) and _watch.last_bad < 429:
                raise   # not a busy server (for example "session terminated"): a new connection is needed
            if isinstance(exc, asyncio.TimeoutError) and time.monotonic() - _health["last_ok"] > LINE_DEAD_SECONDS:
                raise
            failures += 1
            wait = wait_seconds(failures)
            log.warning("clerk %d: poll failed (%s, last HTTP error %s); next poll in %.1f s", clerk,
                        type(exc).__name__, _watch.last_bad or "none", wait)
            await asyncio.sleep(wait)
            continue
        failures = 0
        _health["last_ok"] = time.monotonic()
        _health["polls"] += 1
        _health["polls_total"] += 1
        item = got.get("item")
        if not item:
            await asyncio.sleep(IDLE_PAUSE)
            continue
        if item:
            # Work in the background so this clerk goes straight back to the post office.
            task = asyncio.create_task(handle_safely(session, item))
            _tasks.add(task)
            task.add_done_callback(_tasks.discard)


_tasks: set = set()  # keep running tasks referenced so Python does not drop them


async def watchdog() -> None:
    """Every 15 s: if no clerk has had an answer for STALE_SECONDS, raise so main() reconnects.
    Every 5 minutes: one 'alive' line, so the log shows the relay was listening the whole time."""
    last_report = time.monotonic()
    while True:
        await asyncio.sleep(15)
        quiet = time.monotonic() - _health["last_ok"]
        if quiet > STALE_SECONDS:
            raise TimeoutError(f"no answer from the relay for {quiet:.0f} s")
        if time.monotonic() - last_report >= 300:
            log.info("ALIVE %d polls in the last 5 min, last answer %.1f s ago", _health["polls"], quiet)
            _health["polls"], last_report = 0, time.monotonic()


async def handle_safely(session: ClientSession, item: dict) -> None:
    try:
        await handle(session, item)
    except Exception:
        log.exception("could not finish letter %s", item.get("message_id"))


async def diagnose() -> None:
    """Knock on the relay door by hand and print exactly what it answers (never the key).
    Run:  python -m harness.relay --check"""
    if not RELAY_KEY:
        raise SystemExit("SIMHOURS_RELAY_KEY is not set (use read -rsp, then export).")
    print(f"key loaded: {len(RELAY_KEY)} characters, starts with {RELAY_KEY[:11]!r}")
    for version in ("2025-06-18", "2025-03-26", "2025-11-25"):
        body = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": version, "capabilities": {},
                           "clientInfo": {"name": "bisrat-harness-relay", "version": "0.1.0"}}}
        async with httpx.AsyncClient(timeout=30) as http:
            r = await http.post(RELAY_URL, json=body, headers={
                "Authorization": f"Bearer {RELAY_KEY}",
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
                "MCP-Protocol-Version": version})
        print(f"\nprotocol {version}: HTTP {r.status_code}  content-type={r.headers.get('content-type')}")
        print("session id header:", r.headers.get("mcp-session-id"))
        print("body:", r.text[:800].replace(RELAY_KEY, "<key>"))


async def run_all() -> None:
    """The post-office loop and the approvals sweeper run side by side; the sweeper survives reconnects."""
    from harness import live, pipeline  # noqa: F401  load the build code now, not while an order waits
    resumed = live.resume_open_deliveries()
    if resumed:
        log.info("RESUME: finishing %d deliveries that were in hand before the restart", resumed)
    pipeline.resume_orders()
    sweeper = asyncio.create_task(approvals_sweeper())
    try:
        await main()   # returns only when the relay key is refused
    finally:
        sweeper.cancel()
    await finish_background()   # polling stopped, but work already accepted is still finished


def is_key_refused(exc: BaseException) -> bool:
    if isinstance(exc, BaseExceptionGroup):
        return any(is_key_refused(e) for e in exc.exceptions)
    return isinstance(exc, KeyRefused)


def short_cause(exc: BaseException) -> str:
    """The real reason inside nested exception groups, in one line (the full traceback was 40 lines)."""
    while isinstance(exc, BaseExceptionGroup):
        exc = exc.exceptions[0]
    return f"{type(exc).__name__}: {str(exc)[:200]}"


async def main() -> None:
    if not RELAY_KEY:
        raise SystemExit("SIMHOURS_RELAY_KEY is not set (use read -rsp, then export).")
    headers = {"Authorization": f"Bearer {RELAY_KEY}"}
    failures = 0
    while True:  # reconnect if the network drops, waiting longer after each failure in a row
        await _watch.respect_retry_after()
        polls_before = _health["polls_total"]
        try:
            async with httpx.AsyncClient(headers=headers, timeout=httpx.Timeout(60.0),
                                         event_hooks=_watch.hooks()) as http:
                async with streamable_http_client(RELAY_URL, http_client=http) as (read, write, *_):
                    async with ClientSession(read, write) as session:
                        await asyncio.wait_for(session.initialize(), 30)  # ONE session, reused for every letter
                        _current["session"] = session
                        _health["last_ok"] = time.monotonic()
                        log.info("connected to relay %s", RELAY_URL)
                        # Several clerks collect post at once (the guide allows up to 4 polls), so a
                        # burst of letters is not served one slow round trip at a time. Contract check
                        # lesson: describe must answer within 5 s even when it is 5th in the queue.
                        # TaskGroup, not gather: when one fails, the others stop too (with gather the old
                        # clerks and watchdogs kept running next to the new ones after a reconnect).
                        async with asyncio.TaskGroup() as group:
                            group.create_task(watchdog())
                            for n in range(POLLERS):
                                group.create_task(poll_forever(session, n))
        except Exception as exc:
            _current["session"] = None
            if is_key_refused(exc) or _watch.refused(KEY_REFUSED_LIMIT, KEY_REFUSED_SECONDS):
                log.error("the relay refused our key %d times in a row (401): polling stopped. Check the "
                          "endpoint in Sim Hours, then start the relay again.", _watch.unauthorized)
                return
            failures = 1 if _health["polls_total"] > polls_before else failures + 1
            wait = min(wait_seconds(failures), REPLY_MAX_WAIT if _unsent else 30)
            log.error("relay connection lost (%s); reconnecting in %.1f s (to see the raw answer: "
                      "python -m harness.relay --check)", short_cause(exc), wait)
            await asyncio.sleep(wait)


if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)  # hide one line per poll; keep our letter lines
    # Also keep the log in a file, so every run has its own evidence (run 2 had none).
    os.makedirs("runs", exist_ok=True)
    _file = logging.FileHandler(time.strftime("runs/relay-%Y-%m-%d-%H%M.log"))
    _file.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.getLogger().addHandler(_file)
    asyncio.run(diagnose() if "--check" in sys.argv else run_all())
