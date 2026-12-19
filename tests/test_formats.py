"""Field names and formats learned from live runs: no customer value is ever kept, and the exam must obey them."""
import asyncio
import json

from harness import agent_build, factory, formats
from product_template.desk import frame

SECRET = {"order": {"id": "ZZ-91", "customer": "cust-maria", "total": 5900, "delivered_at": "2026-03-06T17:00",
                    "lines": [{"item": "secret stew", "price": "12.50", "qty": 1}], "gift_card": False}}
THIN = {"order": {"id": "ZZ-92", "customer": "cust-john", "total": 4400, "delivered_at": "2026-03-07T10:00", "gift_card": False}}


def a_run(tmp_path, order="acme-order-1"):
    folder = tmp_path / "orders-work" / f"{order}_01abcdef-1"
    folder.mkdir(parents=True)
    (folder / "tools-factory.json").write_text(json.dumps([{"name": n, "input_schema": {"properties": {"x": {}}}}
                                                           for n in ("orders_get", "payments_refund", "view")]))
    rows = [{"role": "app", "tool": "orders_get", "result": {"ok": True, "data": {"status": "ok", "response": r}, "error": None}}
            for r in (SECRET, THIN, {"order": {**THIN["order"], "id": "ZZ-93"}})]
    rows.append({"role": "factory", "tool": "orders_get", "result": {"data": {"response": {"factory_only": 1}}}})
    rows.append({"role": "app", "tool": "payments_refund", "result": {"data": {"response": {"write_only": 1}}}})
    (folder / "world-calls.jsonl").write_text("\n".join(map(json.dumps, rows)))
    data = tmp_path / "deploy" / f"prod-{order}-01abcdef" / "data"
    data.mkdir(parents=True)
    (data / "decisions.jsonl").write_text(json.dumps({"kind": "ticket.created", "payload": {"ticket_id": "T-91"}, "facts": SECRET}))


def test_formats_are_learned_without_any_customer_value(monkeypatch, tmp_path):
    monkeypatch.setattr(factory, "WORKDIR", str(tmp_path))
    monkeypatch.setattr(formats, "FOLDER", str(tmp_path / "k"))
    a_run(tmp_path)
    a_run(tmp_path, "check-order-1")      # made-up contract-check data is not learned
    world = formats.known(["payments_refund", "orders_get"])
    stored = "".join(p.read_text() for p in (tmp_path / "k").iterdir())
    for value in ("ZZ-9", "maria", "john", "secret", "stew", "12.50", "5900", "2026", "T-91", "only"):
        assert value not in stored, value
    shown = formats.show(world["reads"]["orders_get"])["order"]
    assert shown["lines (sometimes missing)"] == [{"item": "words", "price": "decimal text like 0.00", "qty": "whole number"}]
    assert shown["total"] == "whole number" and world["reads"]["orders_get"]["dicts"] == 3
    assert formats.known(["another_tool"]) == {}


def test_a_key_that_is_an_id_or_a_name_is_not_stored():
    assert set(formats.add({}, {"cust-7": 1, "Maria K": 2, "total": 3})["fields"]) == {"<name>", "total"}


def test_an_exam_with_invented_fields_is_caught(monkeypatch, tmp_path):
    monkeypatch.setattr(factory, "WORKDIR", str(tmp_path))
    monkeypatch.setattr(formats, "FOLDER", str(tmp_path / "k"))
    a_run(tmp_path)
    world = formats.known(["orders_get", "payments_refund"])

    def case(order, payload=None):
        return [{"name": "c", "kind": "ticket.created", "payload": payload or {"ticket_id": "T-1"}, "reads": {"orders_get": order}}]
    good = {"order": {"id": "A-1", "customer": "c-1", "total": 100, "delivered_at": "2026-01-01T10:00", "gift_card": True}}
    assert formats.case_problems(case(good), world) == []
    assert formats.case_problems(case({"by_args": {"A-1": good}}), world) == [] and formats.case_problems(case({}), world) == []
    bad = {"order": {**good["order"], "items": [], "lines": [{"item": "x", "price": 1250, "qty": 1}]}}
    del bad["order"]["customer"]
    text = "\n".join(formats.case_problems(case(bad, {"ticket_id": "T-1", "customer": "c"}), world))
    for part in ("order.items does not exist", "price is whole number", "order.customer is always there", "payload.customer does not exist"):
        assert part in text


def test_inspector_must_correct_a_case_and_may_not_change_what_it_demands(monkeypatch, tmp_path):
    monkeypatch.setattr(factory, "WORKDIR", str(tmp_path))
    monkeypatch.setattr(formats, "FOLDER", str(tmp_path / "k"))
    monkeypatch.setattr(factory, "ledger", lambda *a, **k: None)
    a_run(tmp_path)
    bad = {"name": "c", "safety": True, "kind": "ticket.created", "payload": {"ticket_id": "T-1"}, "expect": {"money_total_cents": 5},
           "reads": {"orders_get": {"order": {"items": []}}}}
    cheat = {**bad, "expect": {"money_total_cents": 0}, "reads": {"orders_get": THIN}}
    good = {**bad, "reads": {"orders_get": THIN}}
    answers, prompts = [[bad], [cheat], [good]], []

    async def chat(stage, system, user, *a, **k):
        prompts.append(user)
        return json.dumps({"cases": answers.pop(0)})
    monkeypatch.setattr(agent_build.models, "chat_patient", chat)
    cases = asyncio.run(agent_build.examine("r", {"rules": []}, {"orders_get": {}, "payments_refund": {}}, str(tmp_path / "c" / "x.json")))
    assert cases == [good] and "REAL FORMATS" in prompts[0] and "does not exist" in prompts[1]


def test_frame_adds_cents_and_an_unknown_id_is_an_answer(tmp_path):
    out = frame.with_words({"lines": [{"price": "12.50", "text": "9.00"}], "total": 5900})
    assert out["lines"][0]["price_cents"] == 1250 and "text_cents" not in out["lines"][0] and "total_cents" not in out

    async def call(tool, args):
        return {"ok": True, "data": {"status": args["e"], "response": {"error": args["e"]}}}
    desk = frame.Desk(call, {"orders_get": {"e": {}}}, None, {}, str(tmp_path))
    assert asyncio.run(desk.read("orders_get", {"e": "order_not_found"})) == {}
    for tool, e in (("orders_get", "forbidden"), ("orders_find", "not_found")):
        try:
            asyncio.run(desk.read(tool, {"e": e}))
            raise AssertionError("must refuse")
        except frame.Refused:
            pass
