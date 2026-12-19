"""The model gateway: every call the harness makes to an AI model goes through here.

Construction picture: the coding agents are subcontractors. This file is the site office's phone
to them. It decides WHICH subcontractor gets each job (routing), keeps the timesheet (time, tokens,
cost per stage, written to the ledger) and stops calling when the budget is spent.

Where the model lives:
  - Sim Hours sandbox (Final 2): SIMHOURS_MODEL_OPENAI_BASE_URL + SIMHOURS_MODEL_API_KEY, budget
    SIMHOURS_BUDGET_USD. The sandbox allows no other internet, so these win when set.
  - Laptop: MODEL_BASE_URL + MODEL_API_KEY in ~/.trp2-secrets.env (for example Gemini's
    OpenAI-compatible address https://generativelanguage.googleapis.com/v1beta/openai/).
Both speak the same OpenAI "chat/completions" shape, so one client serves both.
  - Claude subscription (laptop): MODEL_PROVIDER=claude-cli. Each call runs the Claude Code CLI in
    print mode (`claude -p`), which signs in with the Claude Pro/Max subscription (run `claude` once
    and log in). No API key and no base URL needed. ANTHROPIC_API_KEY is removed from the child's
    environment so the call cannot silently bill the API instead of the subscription.
    Logical names default to the CLI aliases small=sonnet, large=opus (MODEL_SMALL / MODEL_LARGE override).

Routing (ROUTES below): each stage has a first-choice model and a fallback. A fallback is used only
when the first choice fails (error, timeout, unusable answer); every switch is written to the
ledger with its reason, so RESULTS.md can show "routing change, reason, effect" from real files.
"""

import asyncio
import json
import logging
import os
import re
import time

import httpx2 as httpx

log = logging.getLogger("models")


def _env(*names: str, default: str = "") -> str:
    for n in names:
        if os.environ.get(n):
            return os.environ[n]
    return default


PROVIDER = _env("MODEL_PROVIDER", default="openai").lower()   # "openai" (HTTP gateway) or "claude-cli"
CLAUDE_BIN = _env("CLAUDE_BIN", default="claude")
CLAUDE_CLI = PROVIDER in ("claude-cli", "claude", "claude-code")
BASE_URL = _env("SIMHOURS_MODEL_OPENAI_BASE_URL", "MODEL_BASE_URL").rstrip("/")
API_KEY = _env("SIMHOURS_MODEL_API_KEY", "MODEL_API_KEY")
# Optional third provider (17 Dec rehearsal 2: BOTH Gemini models answered 503 "high demand" after retries).
# e.g. OpenRouter: BACKUP_BASE_URL=https://openrouter.ai/api/v1, BACKUP_API_KEY, MODEL_BACKUP=<a model id>.
BACKUP_BASE_URL = _env("BACKUP_BASE_URL").rstrip("/")
BACKUP_API_KEY = _env("BACKUP_API_KEY")
# Tutors' OpenRouter key (3 USD a week): used ONLY after the Claude subscription says its usage limit is reached.
# TUTOR_FIRST=1 (run 4): the other way round, the tutors' key first and Claude only when it fails or its budget is spent.
TUTOR_FIRST = _env("TUTOR_FIRST", default="0") == "1"
# CLAUDE_LAST=1 (run 5): the subscription only when the key AND the free backup both failed.
CLAUDE_LAST = _env("CLAUDE_LAST", default="0") == "1"
TUTOR_TIMEOUT_S = 300.0   # practice, 19 Dec: one answer on the key hung for over 10 minutes
TUTOR_BASE_URL = _env("TUTOR_BASE_URL", default="https://openrouter.ai/api/v1").rstrip("/")
TUTOR_API_KEY = _env("TUTOR_API_KEY")
TUTOR_BUDGET_USD = float(_env("TUTOR_BUDGET_USD", default="2.30"))   # then the free backup: one more call (up to 0.64) must still fit
BUDGET_USD = float(_env("SIMHOURS_BUDGET_USD", "MODEL_BUDGET_USD", default="0") or 0)  # 0 = no limit set

# stage -> [first choice, fallback]. Names are overridable per environment (MODEL_<STAGE>=a,b).
DEFAULT_ROUTES = {
    "analyse": ["small", "large"],      # read brief + conversations into a spec: cheap is enough
    "plan": ["small", "large"],
    "implement": ["large", "small"],    # writing code: the strongest model first
    "examine": ["large", "small"],      # examiner writes hidden checks: never the builder's own call
    "evaluate": ["small", "large"],
    "implement_last": ["large", "small"],   # CLAUDE_LAST: when the key's rounds did not pass the gate
}
MODEL_NAMES = {  # logical name -> real model id; set per environment
    # 17 Dec: Google's API answered 404 for gemini-2.5-* ("no longer available to new users") and named
    # these replacements itself. Check with: python -m harness.models --list
    "small": _env("MODEL_SMALL", default="sonnet" if CLAUDE_CLI else "gemini-3.5-flash-lite"),
    "large": _env("MODEL_LARGE", default="opus" if CLAUDE_CLI else "gemini-3.8-flash"),
    "backup": _env("MODEL_BACKUP"),
    "tutor": _env("MODEL_TUTOR", default="anthropic/claude-sonnet-5.5"),
}


def provider(logical: str) -> tuple[str, str]:
    """(base_url, key) for a logical model: "backup" has its own provider, the rest share the main one."""
    if logical == "backup" and BACKUP_BASE_URL:
        return BACKUP_BASE_URL, BACKUP_API_KEY
    if logical == "tutor":
        return TUTOR_BASE_URL, TUTOR_API_KEY
    return BASE_URL, API_KEY


def tutor_tokens() -> int:
    """The longest answer the tutors' budget can still pay, after 0.06 USD for the question itself. So one
    call can never go past the budget; the budget is what was left when the relay started (start_relay.sh)."""
    room = TUTOR_BUDGET_USD - _tutor["usd"] - 0.06
    return max(0, min(TUTOR_MAX_TOKENS, int(room * 1_000_000 / PRICES["tutor"][1])))


def tutor_ready(stage: str = "implement") -> bool:
    """Is enough left for this stage? Questions and rules are short answers, so the last cents still pay for them."""
    return bool(TUTOR_API_KEY) and tutor_tokens() >= TUTOR_MIN_SHORT.get(stage, TUTOR_MIN_TOKENS)


def is_usage_limit(text: str) -> bool:
    """Any Claude error that speaks of a limit or of usage: we have never seen the real wording, so be generous."""
    return bool(re.search(r"limit|usage", text, re.I))


def after_limit() -> list[str]:
    """Who answers while the Claude subscription is at its limit: the tutors' key, then the free backup."""
    return (["tutor"] if tutor_ready() else []) + (["backup"] if backup_ready() else [])


def backup_ready() -> bool:
    return bool(BACKUP_BASE_URL and BACKUP_API_KEY and MODEL_NAMES.get("backup"))
# USD per 1M tokens (input, output). Estimates unless the gateway returns a cost; labelled in the ledger.
# Thinking effort per stage (Gemini 3.x "thinks" before answering; on 17 Dec gemini-3.8-flash took
# over 60 s for "Say OK" with the default). Low is enough except for writing code. MODEL_REASONING_<STAGE>
# overrides; "off" sends nothing. If a model refuses the field, the call is repeated once without it.
BUSY_WAITS = (10, 30)   # 17 Dec rehearsal: gemini-3.8-flash answered 503 "high demand"; then the next model
REASONING = {"analyse": "low", "plan": "low", "examine": "low", "evaluate": "low", "implement": "low"}  # medium: >420 s on 17 Dec
PRICES = {"small": (0.30, 2.50), "large": (1.25, 10.00), "tutor": (2.00, 10.00)}

_spent = {"usd": 0.0}
_tutor = {"usd": 0.0}
_claude_limit = {"until": 0.0}
LIMIT_PENALTY_S = 3600      # then the subscription is tried again: its answer "limit" comes within seconds
TUTOR_MIN_TOKENS = 25000    # less room than this would cut the product's code off in the middle
TUTOR_MIN_SHORT = {"plan": 6000, "analyse": 6000}   # runs 4 and 5 used at most 2,407 tokens for one
BACKUP_TIMEOUT_S = 180      # the free model may not hold up a live build
TUTOR_MAX_TOKENS = 64000    # without it OpenRouter reserves the model's maximum, more than the key can pay


class ModelUnavailable(Exception):
    pass


_slow_until: dict[str, float] = {}   # logical model -> time until which it goes LAST (it timed out)
SLOW_PENALTY_S = 1800
QUOTA_PENALTY_S = 6 * 3600
_quota_out: dict[str, float] = {}   # logical model -> until when its daily quota is used up


def routes(stage: str) -> list[str]:
    """The stage's models in order. A model that timed out in the last 30 min moves to the end
    (17 Dec rehearsal: gemini-3.8-flash timed out 3 rounds in a row, 7 min each, before the fallback)."""
    override = os.environ.get(f"MODEL_{stage.upper()}")
    order = override.split(",") if override else list(DEFAULT_ROUTES.get(stage, ["small", "large"]))
    order = [m for m in order if m != "tutor" or tutor_ready(stage)]
    if not override and backup_ready():
        order.append("backup")
    if not override and TUTOR_FIRST and tutor_ready(stage) and stage != "implement_last":
        order.insert(0, "tutor")
    if not override and CLAUDE_LAST and stage != "implement_last":
        order.sort(key=lambda m: m not in ("tutor", "backup"))
    now = time.time()
    if CLAUDE_CLI and _claude_limit["until"] > now and after_limit():
        return after_limit()
    ordered = sorted(order, key=lambda m: _slow_until.get(m, 0) > now)
    usable = [m for m in ordered if _quota_out.get(m, 0) <= now]
    return usable or ordered


def spent_usd() -> float:
    return round(_spent["usd"], 4)


async def chat(stage: str, system: str, user: str, run_id: str = "", ledger=None,
               want_json: bool = False, timeout: float = 240.0, transport=None) -> str:
    """Ask a model; try the stage's route in order. Returns the answer text.
    `ledger` is factory.ledger (passed in to avoid an import loop); `transport` is for tests."""
    if not BASE_URL and transport is None and not CLAUDE_CLI:
        raise ModelUnavailable("no model address set (SIMHOURS_MODEL_OPENAI_BASE_URL or MODEL_BASE_URL)")
    last_problem = ""
    order = routes(stage)
    for attempt, logical in enumerate(order):
        if BUDGET_USD and _spent["usd"] >= BUDGET_USD * 0.9:
            raise ModelUnavailable(f"budget nearly spent: ${_spent['usd']:.2f} of ${BUDGET_USD:.2f}")
        model = MODEL_NAMES.get(logical, logical)
        if CLAUDE_CLI and transport is None and logical != "tutor" and not (logical == "backup" and BACKUP_BASE_URL):
            t0 = time.time()
            try:
                text, tin, tout, est = await _claude_cli(model, system, user, want_json, timeout)
            except Exception as exc:
                if "Timeout" in type(exc).__name__:
                    _slow_until[logical] = time.time() + SLOW_PENALTY_S
                if is_usage_limit(str(exc)):   # one limit for every Claude model of the subscription
                    _claude_limit["until"] = time.time() + LIMIT_PENALTY_S
                    if after_limit():
                        order[attempt + 1:] = [m for m in after_limit() if m not in order[:attempt]]
                    else:   # nobody else to ask: the other Claude model may have its own limit
                        _slow_until[logical] = _quota_out[logical] = time.time() + QUOTA_PENALTY_S
                last_problem = f"{model}: {type(exc).__name__}: {str(exc)[:200]}"
                log.warning("model call failed (%s, %s): %s", stage, model, last_problem)
                if ledger:
                    ledger(run_id, "model-fallback", for_stage=stage, model=model, reason=last_problem,
                           next=order[attempt + 1] if attempt + 1 < len(order) else None)
                continue
            if ledger:   # subscription: nothing is billed per call; the CLI's dollar figure is only an estimate
                ledger(run_id, "model-call", for_stage=stage, model=model, route=logical, seconds=round(time.time() - t0, 2),
                       tokens_in=tin, tokens_out=tout, usd=0.0, cost_source="claude subscription (not billed)",
                       api_equivalent_usd=round(est, 6), spent_total=spent_usd())
            return text
        base, key = provider(logical)
        body = {"model": model, "messages": [{"role": "system", "content": system},
                                             {"role": "user", "content": user}], "temperature": 0}
        if logical == "tutor":
            body["max_tokens"] = tutor_tokens()
        if want_json:
            body["response_format"] = {"type": "json_object"}
        effort = os.environ.get(f"MODEL_REASONING_{stage.upper()}", REASONING.get(stage, "low"))
        if logical == "backup":
            effort = os.environ.get("MODEL_REASONING_BACKUP", "off")
        if effort != "off":
            body["reasoning_effort"] = effort
        t0, paid = time.time(), 0.0
        try:
            longest = min(timeout, {"tutor": TUTOR_TIMEOUT_S, "backup": BACKUP_TIMEOUT_S}.get(logical, timeout))
            async with asyncio.timeout(longest), httpx.AsyncClient(timeout=timeout, transport=transport) as http:
                r = await http.post(f"{base or 'http://model'}/chat/completions", json=body,
                                    headers={"Authorization": f"Bearer {key}"})
                for wait in BUSY_WAITS:   # 503 "high demand" / 429: same model again after a pause
                    if r.status_code not in (429, 503) or "quota" in r.text.lower():
                        break   # an exhausted daily quota does not come back in 30 s
                    log.warning("model %s busy (HTTP %s); trying again in %d s", model, r.status_code, wait)
                    if ledger:
                        ledger(run_id, "model-busy", for_stage=stage, model=model, http=r.status_code, wait_s=wait)
                    await asyncio.sleep(wait)
                    r = await http.post(f"{base or 'http://model'}/chat/completions", json=body,
                                        headers={"Authorization": f"Bearer {key}"})
                if r.status_code == 400 and "reasoning" in r.text.lower() and "reasoning_effort" in body:
                    body.pop("reasoning_effort")   # this model does not take the field: ask again without it
                    r = await http.post(f"{base or 'http://model'}/chat/completions", json=body,
                                        headers={"Authorization": f"Bearer {key}"})
            if r.status_code == 429 and "quota" in r.text.lower():
                # 18 Dec 06:45 EAT: gemini-3.8-flash "You exceeded your current quota" on every call.
                # Skip this model for QUOTA_PENALTY_S instead of wasting 40 s per call on it.
                _slow_until[logical] = time.time() + QUOTA_PENALTY_S
                _quota_out[logical] = time.time() + QUOTA_PENALTY_S
            if logical == "backup" and r.status_code in (429, 503):   # still busy after the waits: not on every call
                _slow_until[logical] = time.time() + SLOW_PENALTY_S
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
            data = r.json()
            usage = data.get("usage") or {}
            tin, tout = int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
            price_in, price_out = PRICES.get(logical, (0, 0))
            cost, cost_source = usage.get("cost"), "gateway"
            if cost is None:
                cost, cost_source = (tin * price_in + tout * price_out) / 1_000_000, "estimate from PRICES"
            paid = float(cost)      # an answer we cannot use is paid for too
            _spent["usd"] += paid
            if logical == "tutor":
                _tutor["usd"] += paid
            if data["choices"][0].get("finish_reason") == "length":   # DeepSeek practice, 19 Dec: half a file
                raise RuntimeError(f"answer cut off after {tout} tokens")
            text = data["choices"][0]["message"]["content"] or ""
            if want_json:
                text = repair_json(text)  # still unusable after repair -> counts as a failure -> next model
        except Exception as exc:
            if "Timeout" in type(exc).__name__:
                _slow_until[logical] = time.time() + SLOW_PENALTY_S
            last_problem = f"{model}: {type(exc).__name__}: {str(exc)[:200]}"
            log.warning("model call failed (%s, %s): %s", stage, model, last_problem)
            if ledger:
                ledger(run_id, "model-fallback", for_stage=stage, model=model, reason=last_problem, usd=round(paid, 6),
                       next=order[attempt + 1] if attempt + 1 < len(order) else None)
            continue
        if ledger:
            ledger(run_id, "model-call", for_stage=stage, model=model, route=logical, seconds=round(time.time() - t0, 2),
                   tokens_in=tin, tokens_out=tout, usd=round(float(cost), 6), cost_source=cost_source,
                   spent_total=spent_usd())
        return text
    raise ModelUnavailable(f"every model for '{stage}' failed; last: {last_problem}")


JSON_ONLY = "\n\nReply with exactly one JSON object and nothing else: no prose, no code fence."


async def _claude_cli(model: str, system: str, user: str, want_json: bool, timeout: float):
    """One answer from the Claude Code CLI on the user's subscription: no tools, no project files,
    no saved session. Returns (text, tokens_in, tokens_out, api_equivalent_usd)."""
    import tempfile
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    cmd = [CLAUDE_BIN, "-p", "--output-format", "json", "--model", model,
           "--system-prompt", system + (JSON_ONLY if want_json else ""),
           "--tools", "", "--no-session-persistence"]
    with tempfile.TemporaryDirectory(prefix="claude-call-") as empty:   # no CLAUDE.md / repo to pick up
        proc = await asyncio.create_subprocess_exec(*cmd, cwd=empty, env=env, stdin=asyncio.subprocess.PIPE,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            out, err = await asyncio.wait_for(proc.communicate(user.encode()), timeout)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            raise TimeoutError(f"claude -p took over {timeout:.0f} s") from None
    try:
        data = json.loads(out.decode() or "{}")
    except ValueError:
        data = {}
    if proc.returncode != 0 or data.get("is_error") or "result" not in data:
        why = data.get("result") or err.decode(errors="replace").strip() or out.decode(errors="replace").strip()
        raise RuntimeError(f"claude exit {proc.returncode}: {why[:300]}")
    text = data["result"] or ""
    if want_json:
        text = repair_json(text)   # still broken -> counts as a failure -> next model
    usage = data.get("usage") or {}
    tin = int(usage.get("input_tokens") or 0) + int(usage.get("cache_read_input_tokens") or 0) \
        + int(usage.get("cache_creation_input_tokens") or 0)
    return text, tin, int(usage.get("output_tokens") or 0), float(data.get("total_cost_usd") or 0)


def repair_json(text: str) -> str:
    """Model JSON with small faults (17 Dec: "Expecting ',' delimiter"): fences, words around the object,
    trailing commas. Returns valid JSON text or raises ValueError."""
    t = _strip_fence(text)
    try:
        json.loads(t)
        return t
    except ValueError:
        pass
    start, end = t.find("{"), t.rfind("}")
    if start >= 0 and end > start:
        t = t[start:end + 1]
    t = re.sub(r",\s*([}\]])", r"\1", t)
    json.loads(t)      # raises ValueError if still broken
    return t


PATIENCE_WAITS = tuple(int(x) for x in os.environ.get("MODEL_PATIENCE_WAITS", "60,120,240,300,300").split(","))


async def chat_patient(stage: str, system: str, user: str, run_id: str = "", ledger=None,
                       waits: tuple | None = None, **kw) -> str:
    """For build stages, which have hours (mark_build_complete within ~6 h): when EVERY model is busy,
    wait and try the whole route again (about 17 min in total) before the build gives up."""
    for wait in (*(PATIENCE_WAITS if waits is None else waits), None):
        try:
            return await chat(stage, system, user, run_id=run_id, ledger=ledger, **kw)
        except ModelUnavailable as exc:
            if wait is None or "budget" in str(exc):
                raise
            log.warning("all models unavailable for %s; waiting %d s and trying again", stage, wait)
            if ledger:
                ledger(run_id, "model-wait", for_stage=stage, wait_s=wait, reason=str(exc)[:200])
            await asyncio.sleep(wait)


def _strip_fence(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    return t.strip()


async def _smoke() -> None:
    """python -m harness.models : one tiny call per model, prints OK/time (never the key)."""
    if CLAUDE_CLI:
        print(f"provider: claude-cli ({CLAUDE_BIN}, Claude subscription)  models: {MODEL_NAMES}")
    else:
        print(f"address set: {bool(BASE_URL)}  key set: {bool(API_KEY)}  models: {MODEL_NAMES}")
    for logical in ("small", "large", "backup"):
        if logical == "backup" and not backup_ready():
            print("backup: not set (BACKUP_BASE_URL, BACKUP_API_KEY, MODEL_BACKUP)")
            continue
        t0 = time.time()
        try:
            os.environ["MODEL_PLAN"] = logical        # this one model only, no fallback
            text = await chat("plan", "Answer with one word.", "Say OK.", run_id="smoke",
                              ledger=lambda *a, **k: None, timeout=150)
        except Exception as exc:
            text = f"FAILED: {type(exc).__name__}: {str(exc)[:200]}"
        print(f"{logical:6} {MODEL_NAMES[logical]:30} {time.time() - t0:5.1f} s  -> {str(text)[:80]!r}")


async def _list(which: str = "main") -> None:
    """python -m harness.models --list [backup] : model names this key may use (GET <base>/models).
    For the backup (OpenRouter) only the free ones (id ending ":free") are shown."""
    base, key = provider("backup") if which == "backup" else (BASE_URL, API_KEY)
    async with httpx.AsyncClient(timeout=30) as http:
        r = await http.get(f"{base}/models", headers={"Authorization": f"Bearer {key}"})
    if r.status_code != 200:
        print(f"HTTP {r.status_code}: {r.text[:300]}")
        return
    names = sorted(m.get("id", "").removeprefix("models/") for m in r.json().get("data", []))
    pick = [n for n in names if (n.endswith(":free") if which == "backup" else "gemini" in n)]
    print("\n".join(pick or names))


if __name__ == "__main__":
    import sys
    asyncio.run(_list("backup" if "backup" in sys.argv else "main") if "--list" in sys.argv else _smoke())
