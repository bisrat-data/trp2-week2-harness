"""A restart in the middle of a build (Larkspur run 2, 19 Dec): the build goes on, answers are kept, and
every person has been asked what needs their approval."""
import asyncio
import json
import time

from harness import backoff, factory, pipeline, store

PEOPLE = [{"id": "roisin", "role": "care"}, {"id": "aoife", "role": "accounts"}]


class W:
    def __init__(self):
        self.asked = []

    async def call(self, tool, args):
        self.asked.append((args["persona_id"], args["question"]))
        return {"ok": True, "data": {"reply": "300.00 or more"}}


def test_everyone_is_asked_once_and_never_over_the_limit(monkeypatch, tmp_path):
    monkeypatch.setenv("CONVERSATIONS_DIR", str(tmp_path))
    w = W()
    assert asyncio.run(pipeline.ask_everyone(w, "r", "p", "o", PEOPLE)) == 6
    assert ("aoife", "What needs your approval?") in w.asked and len(factory.conversation_lines("p", "o")) == 6
    assert asyncio.run(pipeline.ask_everyone(w, "r", "p", "o", PEOPLE)) == 0      # after a restart: nothing twice
    for i in range(51):
        pipeline.log_conversation("p", "o", {"persona_id": "roisin", "question": f"q{i}", "answer": "x"})
    monkeypatch.setattr(pipeline, "CORE_QUESTIONS", ["new 1", "new 2", "new 3"])
    assert asyncio.run(pipeline.ask_everyone(w, "r", "p", "o", PEOPLE)) == 2      # 57 asked before, limit 59


def test_only_a_recent_unfinished_build_is_continued(monkeypatch):
    worked = []

    async def work(order_id):
        worked.append(order_id)
    monkeypatch.setattr(pipeline, "work_on_order", work)
    monkeypatch.setattr(factory, "ledger", lambda *a, **k: None)
    monkeypatch.setattr(store, "get_order", lambda o: {"run_id": "r"})

    async def run(row):
        monkeypatch.setattr(store, "newest_orders", lambda n: [row])
        pipeline.resume_orders()
        await backoff.finish_background()
    now = time.time()
    for row in (("a", "new_product", "building", now), ("b", "new_product", "live", now), ("c", "new_product", "failed", now),
                ("d", "change", "building", now), ("e", "new_product", "building", now - 7 * 3600)):
        asyncio.run(run(row))
    assert worked == ["a"]


def test_late_answers_reach_the_spec_writer(monkeypatch):
    from harness import agent_build
    seen = []

    async def chat(stage, system, user, *a, **k):
        seen.append(user)
        return json.dumps({"rules": [], "policy": {}})
    monkeypatch.setattr(agent_build.models, "chat_patient", chat)
    monkeypatch.setattr(factory, "ledger", lambda *a, **k: None)
    talk = [{"persona_id": "x", "question": "q" * 100, "answer": "a" * 400}] * 59 + [{"persona_id": "aoife", "question": "q", "answer": "THE LAST ANSWER"}]
    asyncio.run(agent_build.analyse("r", "b", [], talk, {}))
    assert "THE LAST ANSWER" in seen[0]
