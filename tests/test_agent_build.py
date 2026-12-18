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


def _build(tmp_path, monkeypatch):
    monkeypatch.setattr(factory, "WORKDIR", str(tmp_path / "w"))

    async def fake_chat(stage, system, user, run_id="", ledger=None, want_json=False, timeout=0, transport=None):
        return {"analyse": json.dumps(SPEC), "examine": json.dumps(CASES)}.get(stage, EXAMPLE)
    monkeypatch.setattr(models, "chat", fake_chat)
    assert asyncio.run(agent_build.build("run1", str(tmp_path / "p"), "brief", [], [], TOOLS))["ok"]


def test_change_numbers_only_keeps_code(tmp_path, monkeypatch):
    """Fee 800 -> 500: old logic reads the new mold, cases pass with no new code (round 0)."""
    _build(tmp_path, monkeypatch)
    new_spec = json.loads(json.dumps(SPEC))
    new_spec["policy"]["label_fee_cents"]["value"] = 500
    new_cases = json.loads(json.dumps(CASES))
    new_cases["cases"][0]["expect"]["money_total_cents"] = 9500
    calls = []

    async def fake_chat(stage, system, user, run_id="", ledger=None, want_json=False, timeout=0, transport=None):
        calls.append(stage)
        if stage == "analyse":
            assert "CHANGE ORDER" in user
            return json.dumps({"spec": new_spec, "changed": ["label_fee_cents 800 -> 500"], "needs_new_logic": False})
        if stage == "examine":
            return json.dumps(new_cases)
        raise AssertionError("builder should not be called for a number change")
    monkeypatch.setattr(models, "chat", fake_chat)
    out = asyncio.run(agent_build.change("run1", str(tmp_path / "p"), SPEC, "fee is now $5", TOOLS, "1.1.0"))
    assert out["ok"] and out["rounds"] == 0 and out["changed"] == ["label_fee_cents 800 -> 500"]
    mold = json.load(open(tmp_path / "p" / "desk" / "mold.json"))
    assert mold["version"] == "1.1.0" and mold["policy"]["label_fee_cents"]["value"] == 500


def test_change_unclear_restores_old_files(tmp_path, monkeypatch):
    _build(tmp_path, monkeypatch)
    before = open(tmp_path / "p" / "desk" / "mold.json").read()

    async def fake_chat(stage, system, user, run_id="", ledger=None, want_json=False, timeout=0, transport=None):
        return json.dumps({"spec": SPEC, "changed": ["UNCLEAR: which fee?"], "needs_new_logic": False})
    monkeypatch.setattr(models, "chat", fake_chat)
    out = asyncio.run(agent_build.change("run1", str(tmp_path / "p"), SPEC, "change the fee", TOOLS, "1.1.0"))
    assert not out["ok"] and open(tmp_path / "p" / "desk" / "mold.json").read() == before


def test_change_failing_build_restores_old_logic(tmp_path, monkeypatch):
    _build(tmp_path, monkeypatch)
    old_logic = open(tmp_path / "p" / "desk" / "logic.py").read()

    async def fake_chat(stage, system, user, run_id="", ledger=None, want_json=False, timeout=0, transport=None):
        if stage == "analyse":
            return json.dumps({"spec": SPEC, "changed": ["R12 added"], "needs_new_logic": True})
        if stage == "examine":
            return json.dumps(CASES)
        return EXAMPLE.replace('- int(policy["label_fee_cents"])', "")   # always wrong
    monkeypatch.setattr(models, "chat", fake_chat)
    out = asyncio.run(agent_build.change("run1", str(tmp_path / "p"), SPEC, "add a rule", TOOLS, "1.1.0"))
    assert not out["ok"] and open(tmp_path / "p" / "desk" / "logic.py").read() == old_logic


def test_builder_gets_shapes_not_values(tmp_path):
    path = tmp_path / "c.json"
    path.write_text(json.dumps(CASES["cases"]))
    shapes = agent_build.read_shapes(str(path))
    assert '"remaining": "<int>"' in shapes and "10000" not in shapes and "burned" not in shapes


def test_best_safe_round_ships_as_partial(tmp_path, monkeypatch):
    """Two of three cases pass (no safety failure) every round: ship it labelled partial, not the fallback."""
    monkeypatch.setattr(factory, "WORKDIR", str(tmp_path / "w"))
    monkeypatch.setattr(agent_build, "PARTIAL_MIN", 0.6)
    cases = json.loads(json.dumps(CASES))
    cases["cases"].append({"name": "impossible", "rule": "R1", "kind": "ticket.created",
                           "payload": {"ticket_id": "T3", "order_id": "O1"},
                           "reads": {"helpdesk_get_ticket": {"text": "unused"}, "payments_get_order": ORDER},
                           "expect": {"money_total_cents": 1}})

    async def fake_chat(stage, system, user, run_id="", ledger=None, want_json=False, timeout=0, transport=None):
        return {"analyse": json.dumps(SPEC), "examine": json.dumps(cases)}.get(stage, EXAMPLE)
    monkeypatch.setattr(models, "chat", fake_chat)
    out = asyncio.run(agent_build.build("run1", str(tmp_path / "p"), "brief", [], [], TOOLS))
    assert out["ok"] and out["partial"] and out["verdict"]["passed"] == 2


def test_numbers_change_keeps_the_old_exam(tmp_path, monkeypatch):
    """18 Dec rehearsal 6: a fresh exam for a fee change asked new questions and the change never went live.
    A numbers-only change now sends the live version's cases back to the inspector to update; if it
    changes the case list, a fresh exam is written instead (and the ledger says why)."""
    _build(tmp_path, monkeypatch)
    new_spec = json.loads(json.dumps(SPEC))
    new_spec["policy"]["label_fee_cents"]["value"] = 500
    for renamed in (False, True):
        seen = []

        async def fake_chat(stage, system, user, run_id="", ledger=None, want_json=False, timeout=0, transport=None):
            if stage == "analyse":
                return json.dumps({"spec": new_spec, "changed": ["label_fee_cents 800 -> 500"], "needs_new_logic": False})
            if system == agent_build.RECHECK_SYSTEM:
                seen.append("recheck")
                assert '"refund_less_fee"' in user and "800 -> 500" in user   # the old exam + the change
                c = json.loads(json.dumps(CASES))
                c["cases"][0]["expect"]["money_total_cents"] = 9500
                if renamed:
                    c["cases"][0]["name"] = "something_new"
                return json.dumps(c)
            seen.append("fresh exam")
            c = json.loads(json.dumps(CASES))
            c["cases"][0]["expect"]["money_total_cents"] = 9500
            return json.dumps(c)
        monkeypatch.setattr(models, "chat", fake_chat)
        version = "1.2.0" if renamed else "1.1.0"
        out = asyncio.run(agent_build.change("run1", str(tmp_path / "p"), SPEC, "fee is now $5", TOOLS, version))
        assert out["ok"] and out["rounds"] == 0
        assert seen == (["recheck", "fresh exam"] if renamed else ["recheck"])
        cases = json.load(open(tmp_path / "w" / "hidden-cases" / f"run1-{version}.json"))
        assert cases[0]["expect"]["money_total_cents"] == 9500
