"""Replay a real run's tickets through today's rules, using the world answers recorded in the
evidence folder (no network). Prints one line per ticket: what we decided then, what we decide now.

    python tests/replay_run.py evidence/halden-run-1
"""
import glob
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "product_template"))
from refund_desk.facts import read_facts      # noqa: E402
from refund_desk.mold import Policy           # noqa: E402
from refund_desk.orders import parse_order    # noqa: E402
from refund_desk.rules import decide, money   # noqa: E402


def body(result):
    d = result.get("data", result) if isinstance(result, dict) else {}
    return d.get("response", d) if isinstance(d, dict) else {}


def main(evidence: str):
    calls = []
    for f in sorted(glob.glob(f"{evidence}/orders-work/*/world-calls.jsonl")):
        calls += [json.loads(line) for line in open(f)]
    tickets, orders, returns = {}, {}, {}
    for c in calls:
        if c["tool"] == "helpdesk_get_ticket":
            tickets[c["args"]["ticket_id"]] = body(c["result"])
        elif c["tool"] == "payments_get_order" and not c["result"].get("error"):
            orders[c["args"]["order_id"]] = body(c["result"])
        elif c["tool"] == "helpdesk_customer_returns":
            returns[c["args"]["customer"]] = body(c["result"]).get("count", 0)
    then = {}
    for f in glob.glob(f"{evidence}/deploy/*/data/decisions.jsonl"):
        for line in open(f):
            d = json.loads(line)
            then[d["ticket_id"]] = d
    for tid in sorted(then):
        d = then[tid]
        t = tickets.get(tid, {})
        text = t.get("text") or (t.get("ticket") or {}).get("text", "")
        raw = orders.get(d["order_id"])
        order = parse_order(raw) if raw else None
        facts = read_facts(text)
        new = decide(Policy(), order, facts, d["virtual_now"],
                     returns_last_90=d.get("returns_last_90", 0), identified=order is not None)
        acts = ", ".join(f"{a.kind} {a.line_id} {money(a.amount)}" for a in new.actions)
        print(f"{tid} {d['order_id'] or '-':7} then={d['decision']['outcome']:<11} now={new.outcome:<11} "
              f"{'+'.join(new.rules):<10} {'APPROVAL ' if new.needs_approval else ''}[{acts}]\n      \"{text[:150]}\"")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "evidence/halden-run-1")
