"""A small hand-written logic.py, shown to the coding agent as the expected shape (and used in tests).
It is NOT used for a client: the agent writes logic.py from the client's spec."""

RULES = {"R1": "refund unused items within refund_window_days, less label_fee_cents",
         "R11": "injury or legal threat goes to a person, no money"}


async def gather(kind, payload, read, policy):
    facts = {}
    if kind == "ticket.created":
        ticket = await read("helpdesk_get_ticket", {"ticket_id": payload["ticket_id"]})
        facts["text"] = (ticket.get("_text") or (ticket.get("ticket") or {}).get("_text") or "").lower()
        if payload.get("order_id"):
            facts["order"] = (await read("payments_get_order", {"order_id": payload["order_id"]})).get("order", {})
    return facts


def handoff_actions(payload, reason, policy):
    tid = payload.get("ticket_id")
    if not tid:
        return []
    return [{"tool": "helpdesk_note", "args": {"ticket_id": tid, "text": f"To a person: {reason}"}},
            {"tool": "helpdesk_set_status", "args": {"ticket_id": tid, "status": "with_person"}}]


def decide(kind, payload, facts, policy, now):
    tid = payload.get("ticket_id")
    if kind != "ticket.created":
        return {"rules": [], "summary": f"{kind}: nothing to do", "actions": []}
    text = facts.get("text", "")
    if any(w in text for w in ("burn", "injur", "lawyer", "court")):
        return {"rules": ["R11"], "summary": "to a person", "handoff": True,
                "actions": handoff_actions(payload, "R11 safety or legal", policy)}
    order = facts.get("order") or {}
    lines = order.get("lines") or {}
    line_id, line = next(iter(lines.items()), (None, None))
    if not line:
        return {"rules": ["R9"], "summary": "ask for order",
                "actions": [{"tool": "helpdesk_reply", "args": {"ticket_id": tid, "text": "Please send your order number."}}]}
    amount = max(int(line["remaining"]) - int(policy["label_fee_cents"]), 0)
    return {"rules": ["R1"], "summary": f"refund {amount}",
            "actions": [{"tool": "payments_refund", "args": {"order_id": order["id"], "line_id": line_id, "amount": amount},
                         "money_cents": amount, "key": line_id},
                        {"tool": "helpdesk_reply", "args": {"ticket_id": tid, "text": f"Refunded {amount / 100:.2f} (R1)."}},
                        {"tool": "helpdesk_set_status", "args": {"ticket_id": tid, "status": "solved"}}]}
