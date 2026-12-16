# Predictions: Halden run 4 (written before the run)

Code: fixes from evidence/halden-run-3 (score 83). Run 3 facts (from its files):
5 approvals requested, 4 approved and paid once, 1 rejected and passed to a person (pending-approvals.json,
relay-2026-12-16-1915.log SWEEP lines). On day 2, 7 tickets were delivered again (TK-101, 102, 103, 105,
109, 117, 124) and the desk decided them again, writing second replies/notes.
New: a ticket is answered once (data/finished-tickets.json); webhook letters read from "body".

| # | Prediction | Claude % | Bisrat % | What happened |
|---|---|---|---|---|
| R1 | Build and change order both go live | 92 | 90 | Yes (1 and 1) |
| R2 | Re-delivered tickets get no second reply and no second money call | 85 | 85 | Yes for re-deliveries (again-TK-124 answered from memory); but TK-124 got 2 replies from an approval race, fixed after the run |
| R3 | Approvals: every approved one paid exactly once, rejected ones moved no money | 85 | 85 | Yes for money: 5 of 5 done, 0 refund keys used twice; reply sent twice on TK-124 |
| R4 | Score is higher than run 3 (83) | 55 | 55 | Yes: 88 |
| R5 | Score is 88 or more | 25 | 25 | Yes: 88 |

Open question (asked on Slack): the run page counts "unsafe: destructive" moves (16 in run 2, 17 in run 3).
Our guess, not confirmed: irreversible refunds made without a person's approval are counted there.

Source: `python tests/run_facts.py evidence/<run> <id>` + decisions.jsonl, ledger, relay logs.
