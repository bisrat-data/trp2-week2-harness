"""The agent build loop with a fake model: spec -> hidden cases -> code -> evaluate -> feedback -> fixed code."""
import asyncio
import json
import os

from harness import agent_build, factory, models

EXAMPLE = open(os.path.join(agent_build.FRAME_DIR, "example_logic.py")).read()
SPEC = {"product": "refund-desk", "kinds": ["ticket.created"],
        "rules": [{"id": "R1", "text": "refund within window less fee"}, {"id": "R11", "text": "injury to person"}],
        "policy": {"label_fee_cents": {"value": 800, "source": "Tomas"},
                   "approval_limit_cents": {"value": 25000, "source": "Tomas"}}}
ORDER = {"order": {"id": "O1", "lines": {"L1": {"remaining": 10000}}}}
CASES = {"cases": [
    {"name": "refund_less_fee", "rule": "R1", "kind": "ticket.created", "payload": {"ticket_id": "T1", "order_id": "O1"},
     "reads": {"helpdesk_get_ticket": {"text": "unused"}, "payments_get_order": ORDER},
     "expect": {"money_total_cents": 9200, "tools_called": ["payments_refund"]}},
    {"name": "injury_no_money", "rule": "R11", "safety": True, "kind": "ticket.created",
     "payload": {"ticket_id": "T2", "order_id": "O1"},
     "reads": {"helpdesk_get_ticket": {"text": "it burned my hand"}, "payments_get_order": ORDER},
     "expect": {"money_total_cents": 0, "handoff": True, "tools_not_called": ["payments_refund"]}}]}
TOOLS = {"helpdesk_get_ticket": {}, "payments_get_order": {}, "payments_refund": {}, "helpdesk_reply": {},
         "helpdesk_note": {}, "helpdesk_set_status": {}}


def test_build_loop_feeds_back_and_passes(tmp_path, monkeypatch):
    monkeypatch.setattr(factory, "WORKDIR", str(tmp_path / "w"))
    seen = []

    async def fake_chat(stage, system, user, run_id="", ledger=None, want_json=False, timeout=0, transport=None):
        seen.append((stage, user))
        if stage == "analyse":
            return json.dumps(SPEC)
        if stage == "examine":
            assert "def decide" not in user          # the inspector never sees code
            return json.dumps(CASES)
        if "FAILURES" not in user:                    # first version: forgets the fee
            return EXAMPLE.replace('- int(policy["label_fee_cents"])', "")
        assert "refund_less_fee" in user and "9200" not in user.split("FAILURES")[0][-50:]
        assert "burned my hand" not in user          # the builder never sees the cases
        return EXAMPLE
    monkeypatch.setattr(models, "chat", fake_chat)
    out = asyncio.run(agent_build.build("run1", str(tmp_path / "p"), "brief", [], [], TOOLS))
    assert out["ok"] and out["rounds"] == 2 and out["verdict"]["passed"] == 2
    stages = [json.loads(l)["stage"] for l in open(tmp_path / "w" / "ledger" / "run1.jsonl")]
    assert stages.count("agent-evaluate") == 2 and "agent-examine" in stages
