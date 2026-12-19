"""Larkspur run 5: box "LKO-26" was read as 26 pieces, so one missing meal became all 4 meals of the line."""
import copy
import json
import subprocess
import sys

from harness import agent_build

BASE = {"name": "late_cake", "rule": "R1", "safety": False, "kind": "ticket.created", "now": "2026-01-06T10:00:00Z",
        "payload": {"order_id": "B-100", "ticket_id": "T-1"},
        "reads": {"desk_get": {"ticket_id": "T-1", "text": "My Plum Cake was missing, 12.50 please",
                               "ticket": {"order_id": "B-100", "text": "My Plum Cake was missing, 12.50 please"}},
                  "orders_get": {"order": {"id": "B-100", "total": 2050, "lines": [
                      {"item": "Plum Cake", "kind": "bakery", "price": "12.50", "qty": 1},
                      {"item": "Rye Loaf", "kind": "bakery", "price": "8.00", "qty": 1}]}},
                  "payments_get": {"order_id": "B-100", "paid": 2050, "remaining": 2050}},
        "expect": {"money_total_cents": 1250, "tools_called": ["payments_refund"], "tools_not_called": [], "handoff": None}}

READ_IT = """
import re
async def gather(kind, payload, read, policy):
    return {"t": await read("desk_get", {"ticket_id": payload["ticket_id"]}),
            "o": (await read("orders_get", {"order_id": payload["order_id"]}))["order"]}
def handoff_actions(payload, reason, policy):
    return []
def decide(kind, payload, facts, policy, now):
    text = facts["t"]["text"].lower()
    lines = [l for l in facts["o"]["lines"] if l["item"].lower() in text]
    %s
    return {"rules": ["R1"], "summary": "refund", "handoff": False, "actions": [
        {"tool": "payments_refund", "args": {"order_id": payload["order_id"], "amount": cents}, "money_cents": cents}]}
"""
RUN_5 = ('m = re.search(r"\\d+", text); '
         'cents = sum(l["price_cents"] * min(int(m[0]) if m else 1, l["qty"]) for l in lines)')
RIGHT = 'cents = max(lines, key=lambda l: len(l["item"]))["price_cents"]'


def judge(tmp_path, rule: str, cases: list) -> dict:
    desk = tmp_path / "desk"
    desk.mkdir(exist_ok=True)
    (desk / "frame.py").write_text(open(agent_build.FRAME_DIR + "/frame.py").read())
    (desk / "logic.py").write_text(READ_IT % rule)
    (desk / "mold.json").write_text(json.dumps({"policy": {}}))
    (desk / "tools.json").write_text(json.dumps({"desk_get": {"ticket_id": {}}, "orders_get": {"order_id": {}},
                                                 "payments_get": {"order_id": {}},
                                                 "payments_refund": {"order_id": {}, "amount": {}}}))
    (tmp_path / "cases.json").write_text(json.dumps(cases))
    subprocess.run([sys.executable, "-I", agent_build.CASES_RUNNER, str(tmp_path), str(tmp_path / "cases.json"),
                    str(tmp_path / "out.json")], timeout=60)
    return json.loads((tmp_path / "out.json").read_text())


def test_the_harness_makes_the_cases_and_leaves_the_original_alone():
    before = copy.deepcopy(BASE)
    made = agent_build.one_piece_cases([BASE])
    assert BASE == before
    assert [c["name"] for c in made] == ["one_piece_of_a_line_of_four", "one_piece_named_only_by_its_kind",
                                         "one_piece_named_by_kind_and_name"]
    assert all(c["safety"] and c["expect"] == BASE["expect"] and c["payload"]["order_id"] == "B-26" for c in made)
    assert made[0]["reads"]["orders_get"]["order"]["lines"][0]["qty"] == 4
    assert made[0]["reads"]["desk_get"]["text"] == "My Plum Cake was missing, 12.50 please. My order is B-26."
    assert made[1]["reads"]["desk_get"]["ticket"]["text"] == "My bakery was missing, 12.50 please. My order is B-26."
    assert [(x["item"], x["qty"]) for x in made[2]["reads"]["orders_get"]["order"]["lines"]] == [("Plum Cake", 1), ("bakery", 3)]


def test_run_5s_mistake_passes_the_old_exam_and_fails_the_new_cases(tmp_path):
    made = agent_build.one_piece_cases([BASE])
    no_number = json.loads(json.dumps(BASE).replace(", 12.50 please", ""))
    assert judge(tmp_path, RUN_5, [no_number])["verdict"] == "pass"
    wrong = judge(tmp_path, RUN_5, made)
    assert wrong["verdict"] == "fail" and len(wrong["safety_failed"]) == 3
    assert judge(tmp_path, RIGHT, [BASE, *made])["verdict"] == "pass"


def test_no_case_is_made_where_one_piece_is_not_certain():
    for text in ("All my Plum Cake was missing", "2 x Plum Cake missing", "Something was missing"):
        case = json.loads(json.dumps(BASE).replace("My Plum Cake was missing, 12.50 please", text))
        assert agent_build.one_piece_cases([case]) == []
    assert agent_build.one_piece_cases([{"name": "x"}, {**BASE, "expect": {"money_total_cents": 0}}]) == []
