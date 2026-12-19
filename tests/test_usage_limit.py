"""Claude subscription at its limit: the build goes on with the tutors' key, then with the free backup."""
import asyncio
import json

import pytest

from harness import models

LIMIT = "claude exit 1: You've hit your session limit · resets 6:40pm"


@pytest.fixture
def setup(monkeypatch):
    sent, claude, real = [], [], models.httpx.AsyncClient
    state = {"claude_error": LIMIT, "tutor_status": 200, "cost": 0.5}

    async def cli(model, *a):
        claude.append(model)
        if state["claude_error"]:
            raise RuntimeError(state["claude_error"])
        return "claude", 1, 1, 0.0

    def answer(request):
        body = json.loads(request.content)
        sent.append((str(request.url), request.headers["authorization"], body))
        status = state["tutor_status"] if "tutor.test" in str(request.url) else 200
        return models.httpx.Response(status, json={"choices": [{"message": {"content": body["model"]}}],
                                                   "usage": {"prompt_tokens": 1, "completion_tokens": 1, "cost": state["cost"]}})
    monkeypatch.setattr(models.httpx, "AsyncClient", lambda **k: real(transport=models.httpx.MockTransport(answer)))
    monkeypatch.setattr(models, "_claude_cli", cli)
    for k, v in {"CLAUDE_CLI": True, "TUTOR_BASE_URL": "https://tutor.test/v1", "TUTOR_API_KEY": "tutor-test-key", "TUTOR_BUDGET_USD": 1.0,
                 "BACKUP_BASE_URL": "https://backup.test/v1", "BACKUP_API_KEY": "backup-test-key", "BUDGET_USD": 0,
                 "MODEL_NAMES": {"small": "sonnet", "large": "sonnet", "backup": "glm", "tutor": "sonnet-on-openrouter"},
                 "_claude_limit": {"until": 0.0}, "_tutor": {"usd": 0.0}, "_spent": {"usd": 0.0}, "_slow_until": {}, "_quota_out": {}}.items():
        monkeypatch.setattr(models, k, v)
    return state, sent, claude


def ask(ledger=None):
    return asyncio.run(models.chat("implement", "s", "u", run_id="r", ledger=ledger))


def test_limit_switches_to_the_tutor_key_without_asking_claude_again(setup, caplog):
    state, sent, claude = setup
    notes = []
    assert ask(lambda *a, **k: notes.append((a, k))) == "sonnet-on-openrouter"
    assert ask(lambda *a, **k: notes.append((a, k))) == "sonnet-on-openrouter" and claude == ["sonnet"]
    url, auth, body = sent[0]
    assert url == "https://tutor.test/v1/chat/completions" and auth == "Bearer tutor-test-key" and body["max_tokens"] == 64000
    assert "tutor-test-key" not in str(notes) + caplog.text          # the key is never written down
    assert ask() == "glm" and models._tutor["usd"] == 1.0            # its budget is spent: free backup


def test_claude_is_used_again_after_the_pause(setup):
    state, sent, claude = setup
    ask()
    state["claude_error"], models._claude_limit["until"] = "", 0.0
    assert ask() == "claude"


def test_other_claude_errors_do_not_spend_the_tutor_key(setup):
    state, sent, claude = setup
    state["claude_error"] = "claude exit 1: connection reset"
    assert ask() == "glm" and all("tutor.test" not in s[0] for s in sent)


def test_tutor_refusal_or_missing_key_goes_to_the_free_backup(setup, monkeypatch):
    state, sent, claude = setup
    state["tutor_status"] = 402
    assert ask() == "glm"
    monkeypatch.setattr(models, "TUTOR_API_KEY", "")
    assert ask() == "glm" and len([s for s in sent if "tutor.test" in s[0]]) == 1


def test_tutor_key_first_then_claude_then_the_free_backup(setup, monkeypatch):
    state, sent, claude = setup
    monkeypatch.setattr(models, "TUTOR_FIRST", True)
    state["claude_error"] = ""
    assert ask() == "sonnet-on-openrouter" and claude == []
    state["tutor_status"] = 402                                      # key refused: Claude answers
    assert ask() == "claude"
    state["claude_error"] = LIMIT                                    # both gone: free backup, no second try of the key
    before = len([s for s in sent if "tutor.test" in s[0]])
    assert ask() == "glm" and len([s for s in sent if "tutor.test" in s[0]]) == before + 1
    state.update(tutor_status=200, claude_error="")
    models._claude_limit["until"], models._tutor["usd"] = 0.0, 1.0   # budget spent: Claude answers
    assert ask() == "claude"


@pytest.mark.parametrize("text,limit", [(LIMIT, True), ("Claude AI usage limit reached|1797690000", True),
                                        ("weekly limit reached", True), ("You are out of extra usage", True), ("connection reset by peer", False), ("exit 1: overloaded", False)])
def test_which_errors_are_the_usage_limit(text, limit):
    assert models.is_usage_limit(text) == limit


def test_the_key_never_passes_its_budget_and_a_cut_off_answer_is_paid_but_not_used(setup, monkeypatch):
    state, sent, claude = setup
    monkeypatch.setattr(models, "TUTOR_FIRST", True)
    state.update(claude_error="", cost=0.3)
    while ask() != "claude":
        assert models._tutor["usd"] <= 1.0
    for n, (_, _, body) in enumerate(sent):   # before each call: spent + longest answer + question stay within 1.00
        assert 0.3 * n + body["max_tokens"] * 10 / 1_000_000 + 0.06 <= 1.0 + 1e-9
    assert 1 <= len(sent) <= 3

    rows = []
    models._tutor["usd"] = 0.0
    real = models.httpx.Response
    monkeypatch.setattr(models.httpx, "Response", lambda status, json: real(status, json={
        **json, "choices": [{**json["choices"][0], "finish_reason": "length"}]}))
    assert ask(lambda run, stage, **k: rows.append((stage, k))) == "claude"
    assert models._tutor["usd"] == 0.3 and rows[0][0] == "model-fallback" and rows[0][1]["usd"] == 0.3


def test_run_5_order_key_then_free_backup_then_the_subscription(setup, monkeypatch):
    state, sent, claude = setup
    monkeypatch.setattr(models, "TUTOR_FIRST", True)
    monkeypatch.setattr(models, "CLAUDE_LAST", True)
    state["claude_error"] = ""
    assert models.routes("implement") == ["tutor", "backup", "large", "small"]
    state["tutor_status"] = 402
    assert ask() == "glm" and claude == []
    monkeypatch.setattr(models, "BACKUP_API_KEY", "")
    assert ask() == "claude"


def test_the_last_rounds_go_to_the_subscription(setup, monkeypatch):
    monkeypatch.setattr(models, "TUTOR_FIRST", True)
    monkeypatch.setattr(models, "CLAUDE_LAST", True)
    assert models.routes("implement_last")[0] == "large" and models.routes("implement")[0] == "tutor"
