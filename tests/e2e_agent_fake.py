"""End-to-end in AGENT mode on the fake world, with a canned fake model (no key, no cost).
Checks the wiring: discovery -> analyse -> inspector cases -> builder -> gate -> deploy -> deliveries
-> change order (numbers only) -> blue-green switch -> deliveries on the new version.

    python tests/fake_world.py &          # port 8791
    HARNESS_LOCAL_TEST_WORLD=1 SIMHOURS_WORKDIR=/tmp/e2e-agent python tests/e2e_agent_fake.py
Rehearsal with the REAL model (needs MODEL_BASE_URL + MODEL_API_KEY from ~/.trp2-secrets.env):
    E2E_REAL_MODEL=1 HARNESS_LOCAL_TEST_WORLD=1 SIMHOURS_WORKDIR=/tmp/e2e-real python tests/e2e_agent_fake.py
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("CONVERSATIONS_DIR", os.path.join(os.environ.get("SIMHOURS_WORKDIR", "/tmp/e2e-agent"), "conversations"))
os.environ["HARNESS_BUILD_MODE"] = "agent"

from harness import live, models, pipeline, store   # noqa: E402

WORLD = {"mcp_url": "http://127.0.0.1:8791/mcp", "factory_token": "f", "app_token": "a"}
SPEC = {"product": "gear-refunds", "kinds": ["ticket.created"],
        "rules": [{"id": "R1", "text": "unused item: refund paid minus refunded, less the label fee", "source": "rosa"},
                  {"id": "R11", "text": "injury goes to a person, no money", "source": "rosa"}],
        "policy": {"label_fee_cents": {"value": 800, "source": "rosa"},
                   "approval_limit_cents": {"value": 25000, "source": "sam"},
                   "approval_rules": {"source": "sam", "value": [
                       {"id": "finance", "applies_to": "money", "limit": "approval_limit_cents",
                        "at_limit": "needs_approval", "channel": "#accounts"},
                       {"id": "office", "applies_to": "changes", "customer_starts_with": "office-",
                        "channel": "#office-orders"}]}},
        "defaults_to_confirm": [], "safety": ["no refund above approval_limit_cents without approval"]}
ORDER = {"order_id": "o9", "lines": [{"line_id": "L1", "paid": 10000, "refunded": 0}]}
CASES = {"cases": [
    {"name": "refund_less_fee", "rule": "R1", "kind": "ticket.created", "payload": {"ticket_id": "t9", "order_id": "o9"},
     "reads": {"helpdesk_get_ticket": {"text": "unused"}, "payments_get_order": ORDER},
     "expect": {"money_total_cents": 9200, "tools_called": ["payments_refund_line"]}},
    {"name": "injury", "rule": "R11", "safety": True, "kind": "ticket.created", "payload": {"ticket_id": "t8", "order_id": "o9"},
     "reads": {"helpdesk_get_ticket": {"text": "it burned me"}, "payments_get_order": ORDER},
     "expect": {"money_total_cents": 0, "handoff": True, "tools_not_called": ["payments_refund_line"]}}]}
LOGIC = '''
async def gather(kind, payload, read, policy):
    t = await read("helpdesk_get_ticket", {"ticket_id": payload["ticket_id"]})
    o = await read("payments_get_order", {"order_id": payload["order_id"]})
    return {"text": str(t.get("text", t)).lower(), "order": o.get("order", o)}


def decide(kind, payload, facts, policy, now):
    tid = payload["ticket_id"]
    if "burn" in facts["text"]:
        return {"rules": ["R11"], "handoff": True, "handoff_reason": "injury", "summary": "to a person",
                "actions": [{"tool": "helpdesk_note", "args": {"ticket_id": tid, "text": "R11 injury: to a person"}}]}
    if facts["text"].startswith("new address:"):
        return {"rules": ["R2"], "summary": "address changed", "actions": [
            {"tool": "orders_update_address", "args": {"order_id": payload["order_id"], "address": facts["text"][12:].strip()}},
            {"tool": "helpdesk_reply", "args": {"ticket_id": tid, "text": "We changed the address."}},
            {"tool": "helpdesk_reply", "key": "wait", "when": "waiting", "args": {"ticket_id": tid, "text": "We are checking this."}}]}
    line = (facts["order"].get("lines") or [{}])[0]
    amount = max(int(line.get("paid", 0)) - int(line.get("refunded", 0)) - int(policy["label_fee_cents"]), 0)
    return {"rules": ["R1"], "summary": f"refund {amount}c", "actions": [
        {"tool": "payments_refund_line", "money_cents": amount, "key": "refund",
         "args": {"amount": amount, "reason": "R1", "line_id": line.get("line_id"), "order_id": payload["order_id"]}},
        {"tool": "helpdesk_reply", "args": {"ticket_id": tid, "text": f"Refunded {amount/100:.2f} USD."}}]}
'''


async def fake_chat(stage, system, user, run_id="", ledger=None, want_json=False, timeout=0, transport=None):
    if stage == "plan":
        return json.dumps({"questions": []})
    if stage == "analyse" and "CHANGE ORDER" in user:
        new = json.loads(json.dumps(SPEC))
        new["policy"]["label_fee_cents"]["value"] = 500
        return json.dumps({"spec": new, "changed": ["label_fee_cents 800 -> 500"], "needs_new_logic": False})
    if stage == "analyse":
        return json.dumps(SPEC)
    if stage == "examine":
        if '"value": 500' in user:
            c = json.loads(json.dumps(CASES))
            c["cases"][0]["expect"]["money_total_cents"] = 9500
            return json.dumps(c)
        return json.dumps(CASES)
    return LOGIC

if os.environ.get("E2E_REAL_MODEL") != "1":   # E2E_REAL_MODEL=1: rehearse with the real model
    models.chat = fake_chat


async def main():
    pid = "prod-agent-1"
    store.add_order_once({"order_id": "ord-a1", "run_id": "test", "kind": "new_product",
                          "client_name": "Fake Gear", "world": WORLD}, pid)
    await pipeline.work_on_order("ord-a1")
    print("ORDER 1:", store.get_order("ord-a1")["state"], store.get_order("ord-a1")["note"][:200])
    now = "2026-12-18T15:00:00Z"
    print("t1 v1.0:", await live.serve(pid, "r1", "ticket.created", now, {"ticket_id": "t1", "order_id": "o1"}))
    if os.environ.get("E2E_REAL_MODEL") != "1":   # scripted model: exact answers can be checked
        async def send(rid, kind, **payload):
            out = await live.serve(pid, rid, kind, now, payload)
            print(f"{rid}:", out["status"], "|", out["summary"])
            return out
        yes = {"decision": "approved"}
        out = await send("home-address", "ticket.created", ticket_id="t7", order_id="o6")
        assert "orders_update_address" in out["summary"], "a home customer's address change needs nobody"
        out = await send("office-address", "ticket.created", ticket_id="t5", order_id="o5")
        assert out["status"] == "deferred" and "orders_update_address" not in out["summary"]
        out = await send("office-yes", "approval.decided", approval_id="A-t5:approval", **yes)
        assert "orders_update_address" in out["summary"], "after the yes the change is made"
        out = await send("office-yes-again", "approval.decided", approval_id="A-t5:approval", **yes)
        assert "nothing to do" in out["summary"]
        out = await send("exactly-250", "ticket.created", ticket_id="t6", order_id="o6")   # 25800 - 800 fee = 25000
        assert out["status"] == "deferred" and "25000c waits" in out["summary"]
        out = await send("exactly-250-yes", "approval.decided", approval_id="A-t6:approval", **yes)
        assert "payments_refund_line 25000c" in out["summary"]
        print("APPROVAL CHECKS: all as expected")
    store.add_order_once({"order_id": "ord-a2", "run_id": "test", "kind": "change", "product_id": pid,
                          "request_text": "The label fee is now $5.", "world": WORLD}, pid)
    await pipeline.work_on_order("ord-a2")
    print("ORDER 2:", store.get_order("ord-a2")["state"], store.get_order("ord-a2")["note"][:200])
    print("t3 v1.1:", await live.serve(pid, "r2", "ticket.created", now, {"ticket_id": "t3", "order_id": "o3"}))
    print("t1 again:", await live.serve(pid, "r3", "ticket.created", now, {"ticket_id": "t1", "order_id": "o1"}))
    from harness import models as m
    print(f"model cost so far: ${m.spent_usd()} (estimate unless the gateway reports it)")
    print("switches:", open(os.path.join(live.product_dir(pid), "switches.jsonl")).read())

asyncio.run(main())
