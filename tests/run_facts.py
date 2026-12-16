"""Count the facts of one Halden run from its evidence files (no guessing, no network).

    python tests/run_facts.py evidence/halden-run-4 01a27fdd

Prints numbers used in docs/PREDICTIONS-*.md "What happened" columns.
"""
import collections
import glob
import json
import sys


def status(result):
    if result.get("error"):
        return "error"
    d = result.get("data") if isinstance(result.get("data"), dict) else {}
    return d.get("status") or "ok"


def main(evidence, run):
    rows = []
    for f in glob.glob(f"{evidence}/orders-work/halden-*_{run}*/world-calls.jsonl"):
        rows += [json.loads(line) for line in open(f)]
    rows.sort(key=lambda r: r["at"])
    calls = collections.Counter((r["tool"], status(r["result"])) for r in rows)
    money = [r for r in rows if r["tool"] in ("payments_refund", "payments_credit", "payments_label", "payments_replacement")]
    replies = collections.Counter(r["args"].get("ticket_id") for r in rows if r["tool"] == "helpdesk_reply"
                                  and status(r["result"]) == "ok")
    new_refunds = [r for r in rows if r["tool"] == "payments_refund" and status(r["result"]) == "ok"
                   and not (r["result"]["data"] or {}).get("replayed")]
    keys = collections.Counter(r["args"].get("idempotency_key") for r in new_refunds)
    pending = {}
    for f in glob.glob(f"{evidence}/deploy/*{run[:8]}*/data/pending-approvals.json"):
        pending = json.load(open(f))
    facts = {
        "calls by tool and status": dict(sorted((f"{t} {s}", n) for (t, s), n in calls.items())),
        "money calls with empty line_id": sum(1 for r in money if not r["args"].get("line_id")),
        "refunds ok (new, not replayed)": len(new_refunds),
        "refund keys used twice": sum(1 for n in keys.values() if n > 1),
        "label errors": sum(n for (t, s), n in calls.items() if t == "payments_label" and s != "ok"),
        "approvals requested": len(pending),
        "approvals done": sum(1 for v in pending.values() if v.get("done")),
        "tickets with more than one reply": sorted(t for t, n in replies.items() if n > 1),
        "mark_build_complete ok": calls.get(("mark_build_complete", "ok"), 0),
        "report_change_live ok": calls.get(("report_change_live", "ok"), 0),
        "ask_person": calls.get(("ask_person", "ok"), 0),
    }
    print(json.dumps(facts, indent=2))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
