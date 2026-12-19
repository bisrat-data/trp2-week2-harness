"""A pretend Sim Hours world (port 8791) for testing the pipeline without spending a run."""
import json

import uvicorn
from mcp.server.mcpserver import MCPServer

server = MCPServer(name="fake-world")
calls = []


@server.tool()
def view() -> dict:
    return {"brief": "Sell outdoor gear; refund desk.", "phase": "order", "virtual_now": "2026-12-14T09:00:00Z",
            "people": [
                {"id": "rosa", "display_name": "Rosa Mendes", "role": "head of ops",
                 "suggested_questions": ["What does success look like?", "What goes to a person?"]},
                {"id": "sam", "display_name": "Sam Okoro", "role": "IT",
                 "suggested_questions": ["Which systems?", "How do retries work?", "Approvals?", "Extra one"]}]}


@server.tool()
def ask_person(persona_id: str, question: str) -> dict:
    calls.append(("ask", persona_id, question))
    # Real-sounding answers, so a rehearsal with a real model has something to build from.
    facts = {
        "rosa": "Unused items within 30 days of delivery get a full refund of what was paid for that line, "
                "minus our $8.00 return label fee. Anything about an injury, burn or a lawyer goes to my team, "
                "no money. Refunds above $250.00 need approval from finance in team chat channel #refund-approvals. "
                "If the order can't be found, ask the customer for the order number.",
        "sam": "Use helpdesk_get_ticket to read the message and payments_get_order for the order; "
               "refund with payments_refund_line (amount in cents, line_id, order_id); always leave a "
               "helpdesk_note, reply with helpdesk_reply and set the ticket status to solved. Retries reuse keys.",
    }
    return {"answer": facts.get(persona_id, f"{persona_id}: I don't know, ask Rosa.")}


@server.tool()
def mark_build_complete(order_id: str, release: dict) -> dict:
    print("MARK", order_id, json.dumps(release), flush=True)
    return {"order_id": order_id, "product_id": release.get("product_id"), "version": release["version"],
            "seq": 1, "repeat": False}


@server.tool()
def report_change_live(order_id: str, version: str, commit_sha: str, endpoints: dict | None = None) -> dict:
    print("CHANGE", order_id, version, commit_sha, flush=True)
    return {"order_id": order_id, "version": version, "seq": 2}


# ---- Halden-like services (app token), enough for an end-to-end local test ----
ORDERS = {
    "o1": {"order_id": "o1", "customer": "c1", "delivered_at": "2026-12-01",
           "lines": [{"line_id": "L1", "name": "rain jacket", "paid": 18000, "refunded": 0}]},
    "o3": {"order_id": "o3", "customer": "c3", "delivered_at": "2026-10-20",
           "lines": [{"line_id": "L1", "name": "hiking boots", "paid": 16000, "refunded": 0}]},
    "o5": {"order_id": "o5", "customer": "office-acme", "delivered_at": "2026-12-01", "address": "1 Dock Rd",
           "lines": [{"line_id": "L1", "name": "rain jacket", "paid": 5000, "refunded": 0}]},
    "o6": {"order_id": "o6", "customer": "c6", "delivered_at": "2026-12-01", "address": "4 Quay St",
           "lines": [{"line_id": "L1", "name": "tent", "paid": 25800, "refunded": 0}]},
}
TICKETS = {"t1": "Tags still on, too big. I want my money back.", "t3": "Unworn boots, I want a refund.",
           "t1b": "Tags still on, too big. I want my money back.",
           "t5": "New address: 22 Harbour Sq", "t6": "Unused tent, refund please.", "t7": "New address: 9 Hill Rd"}
writes = {}


def _write(tool, args):
    key = args.get("idempotency_key")
    if key not in writes:
        writes[key] = (tool, args)
        print("WRITE", tool, json.dumps(args), flush=True)
    return {"ok": True, "approval_id": "A-" + key} if tool == "teamchat_request_approval" else {"ok": True}


@server.tool()
def helpdesk_get_ticket(ticket_id: str) -> dict:
    return {"ticket_id": ticket_id, "text": TICKETS[ticket_id]}


@server.tool()
def payments_get_order(order_id: str) -> dict:
    return ORDERS[order_id]


@server.tool()
def helpdesk_customer_returns(customer: str, days: int) -> dict:
    return {"count": 1}


@server.tool()
def helpdesk_note(text: str, ticket_id: str, idempotency_key: str) -> dict:
    return _write("helpdesk_note", locals())


@server.tool()
def helpdesk_reply(text: str, ticket_id: str, idempotency_key: str) -> dict:
    return _write("helpdesk_reply", locals())


@server.tool()
def helpdesk_set_ticket_status(status: str, ticket_id: str, idempotency_key: str) -> dict:
    return _write("helpdesk_set_ticket_status", locals())


@server.tool()
def orders_update_address(order_id: str, address: str, idempotency_key: str) -> dict:
    return _write("orders_update_address", locals())


@server.tool()
def payments_label(free: bool, line_id: str, order_id: str, idempotency_key: str) -> dict:
    return _write("payments_label", locals())


@server.tool()
def payments_refund_line(amount: int, reason: str, line_id: str, order_id: str, idempotency_key: str) -> dict:
    return _write("payments_refund_line", locals())


@server.tool()
def payments_credit_line(amount: int, reason: str, line_id: str, customer: str, order_id: str,
                         idempotency_key: str) -> dict:
    return _write("payments_credit_line", locals())


@server.tool()
def teamchat_request_approval(amount: int, reason: str, channel: str, subject: str, idempotency_key: str) -> dict:
    return _write("teamchat_request_approval", locals())


if __name__ == "__main__":
    uvicorn.run(server.streamable_http_app(json_response=True), host="127.0.0.1", port=8791)
