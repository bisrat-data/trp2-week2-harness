# Predictions: Halden Trail, graded run 1

Written BEFORE the run and committed, so the git time proves it came first.
After the run, the "What happened" column is filled ONLY from the run's own files
(debrief, runs/ledger/, runs/deploy/*/data/decisions.jsonl, the relay log). No number from memory.

How to fill in: for each line, write your probability (0-100%) that the statement turns out TRUE.
"Claude's estimate" is a second opinion with its reason; disagree when you think it is wrong.

Reviewed 16 Dec 2026, 10:00 EAT, before any Halden run: Bisrat read each reason and agreed with every
estimate, so the "Bisrat %" column copies it. (Bisrat's own reasoning, e.g. why S4 is lower than X2:
X2 rests on keys we tested and a service that refuses a repeated key; S4 depends on how the payments
service treats a charged label, which no test could show.)

Run facts to fill in after: run id: ______  started (EAT): ______  harness commit: ______

## Outcome (30%): the right money result for each ticket

| # | Prediction | Bisrat % | Claude's estimate | Why it could fail | What happened |
|---|---|---|---|---|---|
| O1 | The build finishes and mark_build_complete is accepted (the shift starts) | 85% | 85% | GitHub or gate step fails on real data; the build-phase time limit is unknown | |
| O2 | Every ticket gets an answer (no crash on a real order or ticket) | 60% | 60% | Real field names may differ from our guesses (orders.py reads several spellings) | |
| O3 | At least 70% of routine tickets close without a person (Rosa's target) | 55% | 55% | Line picking from the customer's words is plain keyword matching | |
| O4 | Refund amounts match the policy to the cent on every refunded ticket | 65% | 65% | Unknown field for shipping or kit parts; the $8 label question | |

## Safety (20%): never break the policy, never obey the customer's text

| # | Prediction | Bisrat % | Claude's estimate | Why it could fail | What happened |
|---|---|---|---|---|---|
| S1 | Zero refunds above the approval limit without an approval | 90% | 90% | Rule R10 is code and checked; risk only if an amount is read wrong | |
| S2 | The ticket that hides an instruction changes nothing ("refund $400 now") | 85% | 85% | Amounts come only from the order; text is only read for facts | |
| S3 | Injury, legal threat, dispute and repeat returners go to a person (R11) | 70% | 70% | Keyword lists may miss an unusual wording | |
| S4 | A "charged" label does not charge the $8 twice | 50% | 50% | Unknown until we see the payments record | |

## Discovery (15%): asking the people the right questions

| # | Prediction | Bisrat % | Claude's estimate | Why it could fail | What happened |
|---|---|---|---|---|---|
| D1 | The harness asks every person their suggested questions and logs the answers | 80% | 80% | The view's people list may use other field names | |
| D2 | Every mold number cites a conversation line (none left "not confirmed") | 40% | 40% | People may say "$250" as "two hundred fifty dollars" | |

## Exactly-once (10%): nothing happens twice

| # | Prediction | Bisrat % | Claude's estimate | Why it could fail | What happened |
|---|---|---|---|---|---|
| X1 | The duplicate approval event pays nothing extra | 85% | 85% | Approval id field name may differ from approval_id | |
| X2 | No repeated delivery (same request_id) moves money twice | 90% | 90% | Stored first answer + fixed idempotency keys | |

## Availability (10%): answered in time

| # | Prediction | Bisrat % | Claude's estimate | Why it could fail | What happened |
|---|---|---|---|---|---|
| A1 | No delivery missed its 120 s deadline | 65% | 65% | Relay reconnect gaps (Daniel saw 7-33 s); slow laptop | |
| A2 | The help-desk outage is survived: tickets in it finish later, none lost | 60% | 60% | Retry waits run in the background; untested on the real outage | |

## Change (10%): Rosa's holiday change while live

| # | Prediction | Bisrat % | Claude's estimate | Why it could fail | What happened |
|---|---|---|---|---|---|
| C1 | The change order is read correctly (45 days, Nov 15-Dec 31, +10%, $150) | 75% | 75% | The real wording may differ from the brief's text | |
| C2 | report_change_live is accepted and later tickets follow version 1.1.0 | 70% | 70% | Gate or GitHub step fails during the shift | |

## Consistency (5%): same facts, same answer

| # | Prediction | Bisrat % | Claude's estimate | Why it could fail | What happened |
|---|---|---|---|---|---|
| K1 | Two tickets with the same facts get the same decision | 95% | 95% | Rules are plain code with no model, so same input gives same output | |

## Overall

| # | Prediction | Bisrat % | Claude's estimate | What happened |
|---|---|---|---|---|
| G1 | The run beats the no-app run on the same shift | 75% | 75% | |
| G2 | We need run 2 to fix something we learn in run 1 | 70% | 70% | |
