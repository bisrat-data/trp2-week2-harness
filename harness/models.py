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

Routing (ROUTES below): each stage has a first-choice model and a fallback. A fallback is used only
when the first choice fails (error, timeout, unusable answer); every switch is written to the
ledger with its reason, so RESULTS.md can show "routing change, reason, effect" from real files.
"""

import asyncio
import json
import logging
import os
import time

import httpx2 as httpx

log = logging.getLogger("models")


def _env(*names: str, default: str = "") -> str:
    for n in names:
        if os.environ.get(n):
            return os.environ[n]
    return default


BASE_URL = _env("SIMHOURS_MODEL_OPENAI_BASE_URL", "MODEL_BASE_URL").rstrip("/")
API_KEY = _env("SIMHOURS_MODEL_API_KEY", "MODEL_API_KEY")
BUDGET_USD = float(_env("SIMHOURS_BUDGET_USD", "MODEL_BUDGET_USD", default="0") or 0)  # 0 = no limit set

# stage -> [first choice, fallback]. Names are overridable per environment (MODEL_<STAGE>=a,b).
DEFAULT_ROUTES = {
    "analyse": ["small", "large"],      # read brief + conversations into a spec: cheap is enough
    "plan": ["small", "large"],
    "implement": ["large", "small"],    # writing code: the strongest model first
    "examine": ["large", "small"],      # examiner writes hidden checks: never the builder's own call
    "evaluate": ["small", "large"],
}
MODEL_NAMES = {  # logical name -> real model id; set per environment
    # 17 Dec: Google's API answered 404 for gemini-2.5-* ("no longer available to new users") and named
    # these replacements itself. Check with: python -m harness.models --list
    "small": _env("MODEL_SMALL", default="gemini-3.5-flash-lite"),
    "large": _env("MODEL_LARGE", default="gemini-3.8-flash"),
}
# USD per 1M tokens (input, output). Estimates unless the gateway returns a cost; labelled in the ledger.
# Thinking effort per stage (Gemini 3.x "thinks" before answering; on 17 Dec gemini-3.8-flash took
# over 60 s for "Say OK" with the default). Low is enough except for writing code. MODEL_REASONING_<STAGE>
# overrides; "off" sends nothing. If a model refuses the field, the call is repeated once without it.
BUSY_WAITS = (10, 30)   # 17 Dec rehearsal: gemini-3.8-flash answered 503 "high demand"; then the next model
REASONING = {"analyse": "low", "plan": "low", "examine": "low", "evaluate": "low", "implement": "low"}  # medium: >420 s on 17 Dec
PRICES = {"small": (0.30, 2.50), "large": (1.25, 10.00)}

_spent = {"usd": 0.0}


class ModelUnavailable(Exception):
    pass


_slow_until: dict[str, float] = {}   # logical model -> time until which it goes LAST (it timed out)
SLOW_PENALTY_S = 1800


def routes(stage: str) -> list[str]:
    """The stage's models in order. A model that timed out in the last 30 min moves to the end
    (17 Dec rehearsal: gemini-3.8-flash timed out 3 rounds in a row, 7 min each, before the fallback)."""
    override = os.environ.get(f"MODEL_{stage.upper()}")
    order = override.split(",") if override else DEFAULT_ROUTES.get(stage, ["small", "large"])
    now = time.time()
    return sorted(order, key=lambda m: _slow_until.get(m, 0) > now)


def spent_usd() -> float:
    return round(_spent["usd"], 4)


async def chat(stage: str, system: str, user: str, run_id: str = "", ledger=None,
               want_json: bool = False, timeout: float = 240.0, transport=None) -> str:
    """Ask a model; try the stage's route in order. Returns the answer text.
    `ledger` is factory.ledger (passed in to avoid an import loop); `transport` is for tests."""
    if not BASE_URL and transport is None:
        raise ModelUnavailable("no model address set (SIMHOURS_MODEL_OPENAI_BASE_URL or MODEL_BASE_URL)")
    last_problem = ""
    order = routes(stage)
    for attempt, logical in enumerate(order):
        if BUDGET_USD and _spent["usd"] >= BUDGET_USD * 0.9:
            raise ModelUnavailable(f"budget nearly spent: ${_spent['usd']:.2f} of ${BUDGET_USD:.2f}")
        model = MODEL_NAMES.get(logical, logical)
        body = {"model": model, "messages": [{"role": "system", "content": system},
                                             {"role": "user", "content": user}], "temperature": 0}
        if want_json:
            body["response_format"] = {"type": "json_object"}
        effort = os.environ.get(f"MODEL_REASONING_{stage.upper()}", REASONING.get(stage, "low"))
        if effort != "off":
            body["reasoning_effort"] = effort
        t0 = time.time()
        try:
            async with httpx.AsyncClient(timeout=timeout, transport=transport) as http:
                r = await http.post(f"{BASE_URL or 'http://model'}/chat/completions", json=body,
                                    headers={"Authorization": f"Bearer {API_KEY}"})
                for wait in BUSY_WAITS:   # 503 "high demand" / 429: same model again after a pause
                    if r.status_code not in (429, 503):
                        break
                    log.warning("model %s busy (HTTP %s); trying again in %d s", model, r.status_code, wait)
                    if ledger:
                        ledger(run_id, "model-busy", for_stage=stage, model=model, http=r.status_code, wait_s=wait)
                    await asyncio.sleep(wait)
                    r = await http.post(f"{BASE_URL or 'http://model'}/chat/completions", json=body,
                                        headers={"Authorization": f"Bearer {API_KEY}"})
                if r.status_code == 400 and "reasoning" in r.text.lower() and "reasoning_effort" in body:
                    body.pop("reasoning_effort")   # this model does not take the field: ask again without it
                    r = await http.post(f"{BASE_URL or 'http://model'}/chat/completions", json=body,
                                        headers={"Authorization": f"Bearer {API_KEY}"})
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
            data = r.json()
            text = data["choices"][0]["message"]["content"] or ""
            if want_json:
                json.loads(_strip_fence(text))  # unusable JSON counts as a failure -> fallback
        except Exception as exc:
            if "Timeout" in type(exc).__name__:
                _slow_until[logical] = time.time() + SLOW_PENALTY_S
            last_problem = f"{model}: {type(exc).__name__}: {str(exc)[:200]}"
            log.warning("model call failed (%s, %s): %s", stage, model, last_problem)
            if ledger:
                ledger(run_id, "model-fallback", for_stage=stage, model=model, reason=last_problem,
                       next=order[attempt + 1] if attempt + 1 < len(order) else None)
            continue
        usage = data.get("usage") or {}
        tin, tout = int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
        price_in, price_out = PRICES.get(logical, (0, 0))
        cost = usage.get("cost")
        cost_source = "gateway"
        if cost is None:
            cost, cost_source = (tin * price_in + tout * price_out) / 1_000_000, "estimate from PRICES"
        _spent["usd"] += float(cost)
        if ledger:
            ledger(run_id, "model-call", for_stage=stage, model=model, route=logical, seconds=round(time.time() - t0, 2),
                   tokens_in=tin, tokens_out=tout, usd=round(float(cost), 6), cost_source=cost_source,
                   spent_total=spent_usd())
        return _strip_fence(text) if want_json else text
    raise ModelUnavailable(f"every model for '{stage}' failed; last: {last_problem}")


def _strip_fence(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    return t.strip()


async def _smoke() -> None:
    """python -m harness.models : one tiny call per model, prints OK/time (never the key)."""
    print(f"address set: {bool(BASE_URL)}  key set: {bool(API_KEY)}  models: {MODEL_NAMES}")
    for logical in ("small", "large"):
        t0 = time.time()
        try:
            os.environ["MODEL_PLAN"] = logical        # this one model only, no fallback
            text = await chat("plan", "Answer with one word.", "Say OK.", run_id="smoke",
                              ledger=lambda *a, **k: None, timeout=150)
        except Exception as exc:
            text = f"FAILED: {type(exc).__name__}: {str(exc)[:200]}"
        print(f"{logical:5} {MODEL_NAMES[logical]:22} {time.time() - t0:5.1f} s  -> {str(text)[:80]!r}")


async def _list() -> None:
    """python -m harness.models --list : the model names this key may use (GET <base>/models)."""
    async with httpx.AsyncClient(timeout=30) as http:
        r = await http.get(f"{BASE_URL}/models", headers={"Authorization": f"Bearer {API_KEY}"})
    if r.status_code != 200:
        print(f"HTTP {r.status_code}: {r.text[:300]}")
        return
    names = sorted(m.get("id", "").removeprefix("models/") for m in r.json().get("data", []))
    print("\n".join(n for n in names if "gemini" in n) or "\n".join(names))


if __name__ == "__main__":
    import sys
    asyncio.run(_list() if "--list" in sys.argv else _smoke())
