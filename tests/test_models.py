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


FAKE_CLAUDE = """#!/bin/sh
# args: -p --output-format json --model M ...; answers by model name, records it and the env
echo "$5 key=${ANTHROPIC_API_KEY:-none}" >> "$FAKE_LOG"
cat > /dev/null
if [ "$5" = "opus" ]; then echo '{"is_error":true,"result":"Claude usage limit reached; resets 5pm"}'; exit 1; fi
printf '%s\\n' '{"type":"result","is_error":false,"result":"```json\\n{\\"ok\\": 1}\\n```","total_cost_usd":0.02,"usage":{"input_tokens":10,"cache_read_input_tokens":90,"output_tokens":7}}'
"""


def test_claude_cli_provider_uses_subscription_and_falls_back(monkeypatch, tmp_path):
    import stat
    from harness import models
    fake_bin, log_file = tmp_path / "claude", tmp_path / "calls.log"
    fake_bin.write_text(FAKE_CLAUDE)
    fake_bin.chmod(fake_bin.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("FAKE_LOG", str(log_file))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "must-not-leak")
    monkeypatch.setattr(models, "CLAUDE_CLI", True)
    monkeypatch.setattr(models, "CLAUDE_BIN", str(fake_bin))
    monkeypatch.setattr(models, "BASE_URL", "")
    monkeypatch.setattr(models, "MODEL_NAMES", {"small": "sonnet", "large": "opus", "backup": ""})
    monkeypatch.setattr(models, "_slow_until", {})
    monkeypatch.setattr(models, "_quota_out", {})
    rows = []
    out = asyncio.run(models.chat("implement", "s", "u", "r", ledger=lambda run, kind, **f: rows.append((kind, f)),
                                  want_json=True))
    assert json.loads(out) == {"ok": 1}
    assert log_file.read_text().split("\n")[:2] == ["opus key=none", "sonnet key=none"]
    assert [k for k, _ in rows] == ["model-fallback", "model-call"]
    call = rows[1][1]
    assert call["tokens_in"] == 100 and call["usd"] == 0.0 and call["api_equivalent_usd"] == 0.02
    assert models.routes("implement") == ["small"]   # opus parked until its usage window resets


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


def test_the_last_cents_of_the_key_pay_for_short_answers_only(monkeypatch):
    monkeypatch.setattr(models, "TUTOR_API_KEY", "k")
    monkeypatch.setattr(models, "TUTOR_FIRST", True)
    monkeypatch.setattr(models, "TUTOR_BUDGET_USD", 0.1467)
    monkeypatch.setitem(models._tutor, "usd", 0.0)
    monkeypatch.setitem(models._claude_limit, "until", 0.0)
    monkeypatch.setenv("MODEL_ANALYSE", "tutor,large")
    assert models.routes("plan")[0] == "tutor" and models.routes("analyse") == ["tutor", "large"]
    assert "tutor" not in models.routes("implement")
    monkeypatch.setitem(models._tutor, "usd", 0.05)
    assert models.routes("analyse") == ["large"]
