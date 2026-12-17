"""Test the refund desk yourself, with no Sim Hours and no network.

You give a customer's message and a real order from run 4; the desk's own rules decide, and the
script prints the facts it read, the rules, the money and the tool calls the live desk WOULD make.
Nothing is sent anywhere.

    python tests/try_ticket.py HO-101 "The jacket is too big, tags still on, money back please"
    python tests/try_ticket.py HO-108 "The stove leaked and I burned my hand"
    python tests/try_ticket.py HO-101 "Too big, tags on" --day 2026-12-30          # pretend today's date
    python tests/try_ticket.py HO-101 "Too big, tags on" --version 1.1.0           # after the change order
    python tests/try_ticket.py --orders                                              # list the orders you can use
"""
import argparse
import glob
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "product_template"))
from refund_desk.facts import read_facts      # noqa: E402
from refund_desk.mold import Policy, load_policy   # noqa: E402
from refund_desk.orders import parse_order    # noqa: E402
from refund_desk.rules import decide, money   # noqa: E402

EVIDENCE = ROOT / "evidence" / "halden-run-4"
RUN = "01a27fdd"
TOOL_FOR = {"refund": "payments_refund", "credit": "payments_credit", "replacement": "payments_replacement",
            "label": "payments_label", "exchange_offer": "helpdesk_reply (exchange offer)"}


def body(result):
    d = result.get("data", result) if isinstance(result, dict) else {}
    return d.get("response", d) if isinstance(d, dict) else {}


def recorded_orders() -> dict:
    orders = {}
    for f in glob.glob(str(EVIDENCE / "orders-work" / f"halden-*_{RUN}*" / "world-calls.jsonl")):
        for line in open(f):
            c = json.loads(line)
            if c["tool"] == "payments_get_order" and not c["result"].get("error"):
                orders[c["args"]["order_id"]] = body(c["result"])
    return orders


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("order_id", nargs="?")
    p.add_argument("message", nargs="?", default="")
    p.add_argument("--day", default="2026-12-14", help="the 'today' the desk uses (virtual_now), YYYY-MM-DD")
    p.add_argument("--version", default="1.0.0", choices=["1.0.0", "1.1.0"])
    p.add_argument("--returns", type=int, default=0, help="how many returns this customer made in 90 days")
    p.add_argument("--orders", action="store_true")
    a = p.parse_args()
    orders = recorded_orders()
    if a.orders or not a.order_id:
        for oid in sorted(orders):
            o = parse_order(orders[oid])
            items = "; ".join(f"{l.line_id} {l.name} {money(l.paid)}" for l in o.lines)
            print(f"{oid}: delivered {o.delivered}  {items}")
        return
    raw = orders.get(a.order_id)
    if raw is None:
        print(f"{a.order_id} is not in run 4's files. Try: python tests/try_ticket.py --orders")
        return
    mold = EVIDENCE / "deploy" / f"prod-halden-order-1-{RUN}" / "versions" / a.version / "refund_desk" / "mold.json"
    policy = load_policy(str(mold)) if mold.exists() else Policy()
    order = parse_order(raw)
    facts = read_facts(a.message)
    d = decide(policy, order, facts, f"{a.day}T12:00:00Z", returns_last_90=a.returns, identified=True)

    print(f"\nPOLICY  version {a.version}, today = {a.day}")
    print(f"ORDER   {a.order_id}, delivered {order.delivered}: "
          + "; ".join(f"{l.line_id} {l.name} paid {money(l.paid)}" for l in order.lines))
    on = [k for k, v in vars(facts).items() if v and v != "set()"]
    print(f"FACTS   the desk read from the message: {', '.join(on) or 'nothing special'}")
    print(f"RESULT  {d.outcome.upper()}  rules {' + '.join(d.rules)}  ticket -> {d.ticket_status}")
    if d.note:
        print(f"WHY     {d.note}")
    print("CALLS the live desk would make, in order:")
    step = 1
    for name in ("helpdesk_get_ticket", "payments_get_order", "helpdesk_customer_returns"):
        print(f"  {step}. {name}  (read)"); step += 1
    if d.needs_approval:
        print(f"  {step}. teamchat_request_approval  {money(d.approval_amount)} is above the limit "
              f"{money(policy.approval_limit_cents)}: NO money moves until a person says yes"); step += 1
    else:
        for act in d.actions:
            extra = f"{money(act.amount)} on {act.line_id}" + (" (free)" if act.free else "")
            print(f"  {step}. {TOOL_FOR.get(act.kind, act.kind)}  {extra}"); step += 1
    print(f"  {step}. helpdesk_note  (what we did and why)")
    if not d.needs_approval:
        print(f"  {step + 1}. helpdesk_reply  \"{d.reply[:160]}\"")
        print(f"  {step + 2}. helpdesk_set_status  {d.ticket_status}")
    print()


if __name__ == "__main__":
    main()
