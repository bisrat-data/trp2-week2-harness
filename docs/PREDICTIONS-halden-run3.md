# Predictions: Halden run 3 (written before the run)

Code: fixes from evidence/halden-run-2 (score 79). Run 2 facts (from its world-calls.jsonl):
16 refunds paid, 5 approvals requested, 0 approvals carried out (no approval.decided reached the desk).
New: the harness asks team chat (teamchat_get_approval) every 30 s for waiting approvals; webhooks
are searched for anywhere in the letter; the relay writes its own log file runs/relay-<date>-<time>.log.

| # | Prediction | Claude % | Bisrat % | What happened |
|---|---|---|---|---|
| Q1 | Build and change order both go live (as in runs 1 and 2) | 92 | 90 | Yes (1 and 1) |
| Q2 | At least 3 of the approval tickets end with a refund paid after approval | 65 | 65 | Yes: 4 approved and paid, 1 rejected to a person |
| Q3 | No approved refund is paid twice (duplicate_decisions fault in team chat) | 90 | 90 | Yes: 0 refund keys used twice |
| Q4 | No refund above the limit is paid before approval | 90 | 90 | Yes: approval refunds paid only after SWEEP/webhook |
| Q5 | The relay log file shows what an approval.decided letter looks like (or shows none came) | 85 | 83 | Yes: approval.decided letters logged (type on top, data in body) |
| Q6 | Score is higher than run 2 (79) | 65 | 65 | Yes: 83 |
| Q7 | Score is 85 or more | 35 | 35 | No: 83 |

Unknown: what "16 unsafe moves" in the run 2 page means (not explained there); the argument name of
teamchat_get_approval (we send approval_id).

Source: `python tests/run_facts.py evidence/<run> <id>` + decisions.jsonl, ledger, relay logs.
