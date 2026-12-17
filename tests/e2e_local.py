"""End-to-end on the fake world: build -> deliver -> change (blue-green) -> deliver -> approval twice.

Start the fake world first:  python tests/fake_world.py
Then:                        HARNESS_BUILD_MODE=template HARNESS_LOCAL_TEST_WORLD=1 SIMHOURS_WORKDIR=/tmp/e2e python tests/e2e_local.py
With ~/.trp2-secrets.env sourced, the bot makes the TEST repo <org>/halden-trail-refund-desk-test.
Without GitHub App settings the repo step is skipped and the release notes say so.
"""

import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("HARNESS_BUILD_MODE", "template")  # the fake world has no scenario id
os.environ.setdefault("CONVERSATIONS_DIR", os.path.join(os.environ.get("SIMHOURS_WORKDIR", "/tmp/e2e"), "conversations"))

from harness import live, pipeline, store   # noqa: E402

WORLD = {"mcp_url": "http://127.0.0.1:8791/mcp", "factory_token": "f", "app_token": "a"}
CHANGE = ("Our holiday returns policy starts now. Orders delivered from November 15 to December 31 get 45 days "
          "for a full refund; other orders keep 30. Store credit for late returns gets a 10% bonus on the credit "
          "amount, after the label fee. And finance wants to see more of the refunds: the approval limit drops "
          "to $150. Everything else stays the same.")


async def main():
    pid = "prod-ord-1"
    store.add_order_once({"order_id": "ord-1", "run_id": "test", "kind": "new_product",
                          "client_name": "Halden Trail", "world": WORLD}, pid)
    await pipeline.work_on_order("ord-1")
    meta = json.load(open(os.path.join(live.product_dir(pid), "product.json")))
    print("PRODUCT REPO:", meta.get("repo_url"), "| made by bot:", meta.get("repo_ok"), "| problem:", meta.get("repo_problem") or "none")
    print("ORDER 1:", store.get_order("ord-1")["state"], store.get_order("ord-1")["note"][:200])
    now = "2026-12-14T15:00:00Z"
    print("E1 v1:", await live.serve(pid, "r1", "ticket.created", now, {"ticket_id": "t1", "order_id": "o1"}))
    print("E3 v1:", await live.serve(pid, "r2", "ticket.created", now, {"ticket_id": "t3", "order_id": "o3"}))

    store.add_order_once({"order_id": "ord-2", "run_id": "test", "kind": "change", "product_id": pid,
                          "request_text": CHANGE, "world": WORLD}, pid)
    await pipeline.work_on_order("ord-2")
    print("ORDER 2:", store.get_order("ord-2")["state"], store.get_order("ord-2")["note"][:200])
    r = await live.serve(pid, "r3", "ticket.created", now, {"ticket_id": "t1b", "order_id": "o1"})
    print("E1 v1.1:", r)
    event = {"approval_id": "A-t1b:approval", "decision": "approved", "event_id": "ev1"}
    print("approval:", await live.serve(pid, "r4", "approval.decided", now, event))
    print("approval again:", await live.serve(pid, "r5", "approval.decided", now, event))
    print("switches:", open(os.path.join(live.product_dir(pid), "switches.jsonl")).read())


asyncio.run(main())
