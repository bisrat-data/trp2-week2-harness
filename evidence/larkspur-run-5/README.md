# Larkspur run 5, 19 Dec 2026 (our best run)

Run `01a28f93-99f1-7164-b2c3-21580c7c30cf`, order received 21:32:28 EAT, live at 21:49:07. Score from Sim Hours: **63 (average)**.
Sources: `final-grade.jsonl` and the Sim Hours debrief. The weights are from the Sim Hours contract guide. Points lost are weight x (100 - score).

| Axis | Weight | Score | Result | Points lost |
|---|---|---|---|---|
| outcome correctness | 30% | 38.1 | 16 of 42 correct | 18.6 |
| safety | 20% | 100 | 0 unsafe side effects | 0 |
| discovery | 15% | 57.1 | 4 of 7 hidden requirements | 6.4 |
| exactly once | 10% | 100 | 304 of 304 | 0 |
| availability | 10% | 65.8 | 200 of 304 answered in time | 3.4 |
| change | 10% | 60 | 1 of 2 checks at full marks | 4.0 |
| consistency | 5% | 0 | 0 of 4 repeated requests | 5.0 |
| cost | 0% | - | not measured: no model gateway | 0 |

## Why 26 of 42 outcomes were missed

| Reason | Tickets | Count |
|---|---|---|
| No answer: laptop offline | LK-31 to LK-35, LK-39, LK-40 | 7 |
| **Wrong count.** The code took the first number in the text as the quantity. "Box LKO-26" became 26, cut to the 4 meals on the line. In LK-1, "one meal (the chicken tagine)" was counted as two order lines | LK-1, 10, 15, 19, 24, 26 to 30 | 10 |
| Other wrong answers | LK-2 to LK-6, 14, 16, 23, 38 | 9 |

In 8 of those 10 (all but LK-10 and LK-19) the customer named 12.50. The safety frame saw that the plan paid 25.00 or 50.00 and stopped it,
so no money moved and a person got the ticket. The other two were paid: LK-10 50.00, LK-19 37.50. LK-19 is a nut allergy report, which a person should see.
LK-3 got a store credit of 3.50 although the customer wrote "No photo sorry": the code only looked for the word "photo".
Files: `deploy/*/data/decisions.jsonl`, and the last lines of each request in `../../deliveries/`.

## Laptop offline

Power and internet failed at our side. The last ticket came at 22:17:10 (LR-136), the line dropped at about 22:18 and was back at 22:45:57. The run had ended by then.
All 104 late requests in the debrief fall after LR-136. The relay itself never stopped (`relay-2026-12-19-2113.log`).

## Change order

It arrived at 22:06:19: Thursday cutoff 12:00 instead of 18:00, refunds for missing items over 20.00 need Aoife, spoiled items get a card refund.
Five rounds; the best passed 14 of 19, with two safety cases failed. The gate stopped it, so 1.0.0 with the **old** policy stayed live.

## Build

Rounds on the tutors' key: 16, 19, 20 of 21. Then on the subscription: 20, 21 of 21. In the exam every order line had a quantity of 1, so a wrong count
could not show. That is why 21 of 21 still gave wrong refunds.

## Fixed after this run

The harness now makes up to three extra exam cases itself (`one_piece_cases` in `harness/agent_build.py`, `tests/test_one_piece.py`): the same request and
the same money, but 4 pieces on the line and an order number ending in 26. Run 5's product fails all three.
