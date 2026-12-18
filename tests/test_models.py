import asyncio
import json

import httpx2 as httpx

from harness import models


def fake(answers):
    calls = []

    def handler(request):
        body = json.loads(request.content)
        calls.append(body["model"])
        status, text = answers.pop(0)
        if status != 200:
            return httpx.Response(status, text="down")
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}],
                                         "usage": {"prompt_tokens": 1000, "completion_tokens": 500}})
    return httpx.MockTransport(handler), calls


def test_fallback_is_logged_with_reason_and_cost_is_counted():
    rows = []
    transport, calls = fake([(500, ""), (200, '```json\n{"ok": true}\n```')])
    out = asyncio.run(models.chat("implement", "s", "u", "run1", ledger=lambda run, stage, **f: rows.append((stage, f)),
                                  want_json=True, transport=transport))
    assert json.loads(out) == {"ok": True}
    assert calls == [models.MODEL_NAMES["large"], models.MODEL_NAMES["small"]]
    assert rows[0][0] == "model-fallback" and "HTTP 500" in rows[0][1]["reason"]
    assert rows[1][0] == "model-call" and rows[1][1]["tokens_in"] == 1000 and rows[1][1]["usd"] > 0


def test_bad_json_counts_as_failure():
    transport, calls = fake([(200, "not json"), (200, "{}")])
    assert asyncio.run(models.chat("analyse", "s", "u", want_json=True, transport=transport)) == "{}"
    assert len(calls) == 2


def test_busy_model_is_retried_before_fallback(monkeypatch):
    import asyncio
    import httpx2 as httpx
    from harness import models
    monkeypatch.setattr(models, "BUSY_WAITS", (0, 0))
    monkeypatch.setattr(models, "BASE_URL", "http://m")
    answers = iter([503, 200])

    def handler(request):
        code = next(answers)
        if code == 503:
            return httpx.Response(503, json={"error": "high demand"})
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}], "usage": {}})
    events = []
    out = asyncio.run(models.chat("plan", "s", "u", ledger=lambda run, kind, **k: events.append(kind),
                                  transport=httpx.MockTransport(handler)))
    assert out == "OK" and events == ["model-busy", "model-call"]


def test_timed_out_model_goes_last(monkeypatch):
    import time
    from harness import models
    monkeypatch.setattr(models, "_slow_until", {"large": time.time() + 60})
    assert models.routes("implement") == ["small", "large"]
    monkeypatch.setattr(models, "_slow_until", {})
    assert models.routes("implement") == ["large", "small"]


def test_repair_json_fixes_small_faults():
    from harness import models
    assert models.json.loads(models.repair_json('Here it is:\n```json\n{"a": [1, 2,], "b": 3,}\n```'))["b"] == 3


def test_patient_chat_waits_when_all_busy(monkeypatch):
    import asyncio
    from harness import models
    calls = []

    async def fake(stage, system, user, run_id="", ledger=None, **kw):
        calls.append(1)
        if len(calls) < 3:
            raise models.ModelUnavailable("every model busy")
        return "ok"
    monkeypatch.setattr(models, "chat", fake)
    events = []
    out = asyncio.run(models.chat_patient("analyse", "s", "u", "run", lambda r, k, **f: events.append(k), waits=(0, 0, 0)))
    assert out == "ok" and len(calls) == 3 and events == ["model-wait", "model-wait"]


def test_backup_joins_route_when_configured(monkeypatch):
    from harness import models
    monkeypatch.setattr(models, "BACKUP_BASE_URL", "https://openrouter.ai/api/v1")
    monkeypatch.setattr(models, "BACKUP_API_KEY", "k")
    monkeypatch.setitem(models.MODEL_NAMES, "backup", "some/model:free")
    monkeypatch.setattr(models, "_slow_until", {})
    assert models.routes("examine") == ["large", "small", "backup"]
    assert models.provider("backup")[0].startswith("https://openrouter")


def test_quota_exhausted_model_is_skipped(monkeypatch):
    import asyncio
    import httpx2 as httpx
    from harness import models
    monkeypatch.setattr(models, "BASE_URL", "http://m")
    monkeypatch.setattr(models, "_slow_until", {})
    monkeypatch.setattr(models, "_quota_out", {})
    seen = []

    def handler(request):
        import json as j
        model = j.loads(request.content)["model"]
        seen.append(model)
        if model == models.MODEL_NAMES["large"]:
            return httpx.Response(429, json={"error": {"message": "You exceeded your current quota"}})
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}], "usage": {}})
    t = httpx.MockTransport(handler)
    assert asyncio.run(models.chat("implement", "s", "u", transport=t)) == "OK"
    assert seen == [models.MODEL_NAMES["large"], models.MODEL_NAMES["small"]]   # no 10 s / 30 s waits
    seen.clear()
    asyncio.run(models.chat("implement", "s", "u", transport=t))
    assert seen == [models.MODEL_NAMES["small"]]   # large skipped while its quota is out
