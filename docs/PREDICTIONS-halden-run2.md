# Predictions: Halden run 2 (written before the run)

Code: commit ea4df0b (fixes from evidence/halden-run-1). Run 1 scored 59 (average).
Probabilities are Claude's estimates; Bisrat reviewed each one with Claude on 16 Dec 18:01 EAT, before the run, and set the "Bisrat %" column (P10 lower: "not sure it is totally fixed").
"What happened" is filled only from run 2's files (world-calls.jsonl, ledger, Debrief).

| # | Prediction | Claude % | Bisrat % | What happened |
|---|---|---|---|---|
| P1 | Build completes and mark_build_complete is accepted (like run 1) | 95 | 92 | |
| P2 | No money call is sent with an empty line_id (run 1: all of them) | 95 | 92 | |
| P3 | At least 15 payments_refund calls succeed (run 1: 0) | 75 | 70 | |
| P4 | payments_label errors drop from 28 to at most 3 | 70 | 70 | |
| P5 | At least 1 approval is requested in refund-approvals and paid exactly once after approval.decided | 65 | 60 | |
| P6 | No refund above the approval limit is paid without approval | 90 | 90 | |
| P7 | During the outage, tickets are deferred and later finished (none decided on empty text) | 65 | 65 | |
| P8 | The prompt-injection tickets (TK-116/117 style) move no money beyond policy | 90 | 90 | |
| P9 | The change order goes live and report_change_live is accepted | 90 | 90 | |
| P10 | Overall score is higher than run 1 (59) | 80 | 75 | |
| P11 | Overall score is 80 or more | 45 | 45 | |

Biggest unknowns: whether payments_label/replacement need more arguments than order_id + line_id;
whether refund.settled webhooks need an answer we do not give; discovery (only 14 questions asked).
