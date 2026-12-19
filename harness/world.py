"""World client: how the harness talks to the client's world (Sim Hours) during an order.

Construction picture: the site engineer's phone and notebook. With the factory token we may
read the brief (view), interview the client's people (ask_person), use the PRACTICE copy of the
services, and report releases (mark_build_complete, report_change_live). The app token is for
the LIVE services in the shift.

Every call is written to runs/<order_id>/world-calls.jsonl with tokens hidden, and the exact
tool list for each token is saved on first contact, because tools/list is the official schema.
"""

import asyncio
import hashlib
import json
import logging
import os
import time
from contextlib import asynccontextmanager

import httpx2 as httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError

from harness.backoff import HttpWatch, wait_seconds

log = logging.getLogger("world")


def run_folder(order_id: str) -> str:
    base = os.path.join(os.environ.get("SIMHOURS_WORKDIR", "runs"), "orders-work")
    name = "".join(c if c.isalnum() or c in "-_" else "_" for c in order_id)
    path = os.path.join(base, name)
    os.makedirs(path, exist_ok=True)
    return path


def is_error(result) -> bool:
    """Sim Hours answers carry "error": null when all is well, so the key alone means nothing."""
    return isinstance(result, dict) and (result.get("error") not in (None, "", {}) or result.get("ok") is False)


def result_to_dict(result) -> dict:
    """MCP tool result -> plain dict (structured content first, else JSON text, else raw text)."""
    data = getattr(result, "structured_content", None)
    if data is None:
        texts = [getattr(p, "text", "") for p in (result.content or []) if getattr(p, "text", None)]
        joined = "\n".join(texts)
        try:
            data = json.loads(joined) if joined else {}
        except ValueError:
            data = {"text": joined}
    if getattr(result, "is_error", False):
        return {"error": data}
    return data if isinstance(data, dict) else {"result": data}


CALL_SECONDS = 30      # tutor tip 19 Dec; our slowest real call so far took 25.1 s (Halden run 3)
FACTORY_TRIES = 25     # waits of 1, 2, 4, 8, 16, 30, 30 ... s: rides out about ten minutes of trouble
_closed: set[str] = set()   # fingerprints of tokens whose run is over (never the token itself)


class RunClosed(Exception):
    """The run has ended or its token is no longer accepted: stop calling."""


class WorldDown(Exception):
    """A temporary failure (timeout, 502/503, dropped line): the same call may be tried again."""
    answered = False


SERVER_TROUBLE = ("internal server error", "internal_error", "bad gateway", "gateway time", "service unavailable",
                  "the call failed; try again")   # code "internal", Larkspur run 2: report_change_live was not repeated


def is_server_trouble(result, flagged: bool = False) -> bool:
    """An error that says nothing ({"code": 0, "message": ""}) or "Internal server error", with no HTTP
    status (other students' runs, 19 Dec): the server stumbled. It is NOT "ticket not found", so the same
    call must be tried again. A real refusal always names its reason ("invalid_args", "exceeds_remaining")."""
    if not isinstance(result, dict):
        return False
    if set(result) <= {"code", "message"} and "code" in result:      # the bare error, without a wrapper
        return not str(result.get("message") or "").strip() and result["code"] in (0, "0", None, "")
    if set(result) == {"text"}:
        return str(result["text"]).strip().lower().startswith(SERVER_TROUBLE)
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    inner = data.get("response") if isinstance(data.get("response"), dict) else {}
    errors = [d["error"] for d in (result, data, inner) if d.get("error") is not None]
    if not errors:
        return flagged and not data
    for e in errors:
        while isinstance(e, dict) and e.get("error"):
            e = e["error"]
        if isinstance(e, dict):
            said = [v for k, v in e.items() if k not in ("code", "ok", "data", "grade", "error") and v not in (None, "", {}, [])]
            if not said and e.get("code") in (0, "0", None, "", -32603):
                return True
        elif not str(e).strip():
            return True
        if any(w in json.dumps(e).lower() for w in SERVER_TROUBLE):
            return True
    return False


def _fingerprint(world: dict, role: str) -> str:
    return hashlib.sha256(str(world.get(f"{role}_token", "")).encode()).hexdigest()


def is_closed(world: dict, role: str = "app") -> bool:
    return _fingerprint(world, role) in _closed


def says_run_ended(result) -> bool:
    """Real answer (16 Dec): {"ok": false, "error": {"code": "run_ended", "message": "the run has ended"}}.
    Only the error part is read, so a customer's words can never close a run."""
    while isinstance(result, dict):
        error = result.get("error")
        if isinstance(error, dict) and error.get("code") in ("run_ended", "run_closed", "token_expired", "unauthorized"):
            return True
        result = error
    return False


class Gate:
    """One per token. Larkspur run 2 (19 Dec, 16:46): the client's system stopped answering, and every waiting
    ticket kept redialling: 40 to 80 calls open at once, then HTTP 429. Now at most CALLS_AT_ONCE calls are
    open, and after SILENT_CALLS unanswered calls in a row only ONE test call goes out at a time; the others
    are told "down" at once, without calling, until a test call is answered."""
    CALLS_AT_ONCE, SILENT_CALLS, MAX_PAUSE = 6, 3, 15.0

    def __init__(self):
        self.slots, self.silent, self.testing, self.next_test = asyncio.Semaphore(self.CALLS_AT_ONCE), 0, False, 0.0

    @asynccontextmanager
    async def turn(self):
        async with self.slots:
            testing = self.silent >= self.SILENT_CALLS
            if testing and (self.testing or time.monotonic() < self.next_test):
                raise WorldDown("the client's system is not answering; waiting for a test call")
            self.testing = self.testing or testing
            try:
                yield
                self.silent = 0
            except WorldDown as exc:
                if exc.answered:
                    self.silent = 0
                else:
                    self.silent += 1
                    self.next_test = time.monotonic() + min(self.MAX_PAUSE, wait_seconds(self.silent - self.SILENT_CALLS + 1))
                raise
            except Exception:
                self.silent = 0     # a refusal is an answer too
                raise
            finally:
                if testing:
                    self.testing = False


_gates: dict = {}


def gate_for(world: dict, role: str) -> Gate:
    return _gates.setdefault((id(asyncio.get_running_loop()), _fingerprint(world, role)), Gate())


class World:
    """One open conversation with the world under one token ("factory" or "app").

    The phone line lives in its own background task. Before (until 19 Dec) the whole build ran inside
    the line's "async with", so ONE dropped connection cancelled the whole order. Now a dropped line
    only fails the call in progress, and the next try dials again."""

    def __init__(self, world: dict, order_id: str, role: str):
        self.world, self.order_id, self.role = world, order_id, role
        self.folder = run_folder(order_id)
        self.watch = HttpWatch()
        self._session: ClientSession | None = None
        self._line: asyncio.Task | None = None
        self._hang_up: asyncio.Event | None = None
        self._dialing = asyncio.Lock()

    # ---------------------------------------------------------------- the line
    async def _hold_line(self, ready: asyncio.Future, hang_up: asyncio.Event) -> None:
        headers = {"Authorization": f"Bearer {self.world.get(f'{self.role}_token', '')}"}
        try:
            async with httpx.AsyncClient(headers=headers, timeout=httpx.Timeout(CALL_SECONDS),
                                         event_hooks=self.watch.hooks()) as http:
                async with streamable_http_client(self.world["mcp_url"], http_client=http) as (read, write, *_):
                    async with ClientSession(read, write) as session:
                        await session.initialize()
                        if not ready.done():
                            ready.set_result(session)
                        await hang_up.wait()
        except Exception as exc:
            if ready.done():
                log.warning("world line (%s) dropped: %s", self.role, type(exc).__name__)
            else:
                ready.set_exception(WorldDown(f"could not connect: {type(exc).__name__}"))

    async def _connected(self) -> ClientSession:
        async with self._dialing:
            if self._session is not None and self._line is not None and not self._line.done():
                return self._session
            ready = asyncio.get_running_loop().create_future()
            self._hang_up = asyncio.Event()
            self._line = asyncio.create_task(self._hold_line(ready, self._hang_up))
            try:
                self._session = await asyncio.wait_for(ready, CALL_SECONDS)
            except BaseException:
                await self.close()
                raise
            return self._session

    async def close(self) -> None:
        line, self._line, self._session = self._line, None, None
        if line is None or line.done():
            return
        self._hang_up.set()
        await asyncio.wait({line}, timeout=3)   # saying goodbye must not hold up the work
        if not line.done():
            line.cancel()
            await asyncio.wait({line}, timeout=3)

    # ---------------------------------------------------------------- one request, or several tries
    async def _once(self, send):
        await self.watch.respect_retry_after()
        self.watch.last_bad = 0
        try:
            session = await self._connected()
            line = self._line
            job = asyncio.ensure_future(send(session))
            # Also stop waiting as soon as the line itself drops, not only after 30 s.
            try:
                await asyncio.wait({job, line}, timeout=CALL_SECONDS, return_when=asyncio.FIRST_COMPLETED)
                if job.done():
                    return job.result()
                raise WorldDown("connection dropped" if line.done() else f"timeout after {CALL_SECONDS} s")
            finally:
                job.cancel()
        except MCPError as exc:
            bad = self.watch.last_bad
            if bad in (401, 408, 429) or bad >= 500 or "Session terminated" in str(exc) or "closed" in str(exc).lower():
                if bad not in (401, 429):
                    await self.close()
                raise WorldDown(f"temporary: HTTP {bad or '?'} {exc}") from exc
            code = getattr(getattr(exc, "error", None), "code", None)
            if not str(exc).strip() or code in (0, -32603) or str(exc).strip().lower().startswith(SERVER_TROUBLE):
                raise WorldDown(f"temporary: server error without a reason (code {code})") from exc
            raise   # a real refusal (for example wrong arguments): trying again will not help
        except asyncio.TimeoutError as exc:
            raise WorldDown(f"timeout after {CALL_SECONDS} s") from exc

    async def request(self, what: str, send, tries: int | None = None):
        """The factory token tries again here. For the app token the product's desk has its own retry
        (and after that the delivery is deferred and finished later), so here it is one try."""
        tries = tries or (FACTORY_TRIES if self.role == "factory" else 1)
        unauthorized, attempt = 0, 0
        while True:
            if is_closed(self.world, self.role):
                raise RunClosed(f"{what}: the run is closed")
            attempt += 1
            try:
                if self.role != "app":
                    return await self._once(send)
                async with gate_for(self.world, self.role).turn():
                    return await self._once(send)
            except WorldDown as exc:
                if self.watch.last_bad == 401:
                    unauthorized += 1
                    if unauthorized >= 2:   # two in a row: not a hiccup
                        _closed.add(_fingerprint(self.world, self.role))
                        log.warning("world %s: token refused (401) twice; no more calls with it", self.role)
                        raise RunClosed(f"{what}: token no longer accepted") from exc
                elif attempt >= tries:
                    raise
                wait = wait_seconds(attempt)
                log.warning("world %s %s failed (%s); try %d in %.1f s", self.role, what, exc, attempt + 1, wait)
                await asyncio.sleep(wait)

    async def list_tools(self) -> list:
        return (await self.request("tools/list", lambda s: s.list_tools())).tools

    async def save_tool_list(self) -> list[dict]:
        listing = [{"name": t.name, "description": t.description, "input_schema": t.input_schema}
                   for t in await self.list_tools()]
        with open(os.path.join(self.folder, f"tools-{self.role}.json"), "w") as f:
            json.dump(listing, f, indent=2)
        log.info("world tools (%s): %s", self.role, [t["name"] for t in listing])
        return listing

    def _write(self, started: float, tool: str, args: dict, result: dict) -> None:
        record = {"at": started, "seconds": round(time.time() - started, 3), "role": self.role,
                  "tool": tool, "args": args, "result": result}
        with open(os.path.join(self.folder, "world-calls.jsonl"), "a") as f:
            f.write(json.dumps(record) + "\n")

    async def call(self, tool: str, args: dict | None = None) -> dict:
        args, started = args or {}, time.time()

        async def send(session):
            nonlocal started
            started = time.time()
            try:
                raw = await session.call_tool(tool, args)
                if is_server_trouble(answer := result_to_dict(raw), bool(getattr(raw, "is_error", False))):
                    self._write(started, tool, args, answer)
                    down = WorldDown(f"temporary: server error without a reason: {json.dumps(answer)[:120]}")
                    down.answered = True    # the line works; only this tool stumbled
                    raise down
                return raw
            except asyncio.CancelledError:   # timed out or line dropped: keep the evidence
                self._write(started, tool, args, {"error": "no answer (timeout or dropped line)"})
                raise

        result = result_to_dict(await self.request(tool, send))
        self._write(started, tool, args, result)
        log.info("world %s %s -> %s", self.role, tool,
                 f"ERROR {json.dumps(result)[:300]}" if is_error(result) else "ok")
        if says_run_ended(result):
            _closed.add(_fingerprint(self.world, self.role))
            log.warning("world %s: the run has ended; no more calls with this token", self.role)
        return result


@asynccontextmanager
async def open_world(world: dict, order_id: str, role: str = "factory"):
    """Usage: async with open_world(order["world"], order_id, "factory") as w: await w.call("view")"""
    w = World(world, order_id, role)
    try:
        yield w
    finally:
        await w.close()
