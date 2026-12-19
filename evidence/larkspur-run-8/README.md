# Larkspur run 8, 20 Dec 2026 (the run we submit)

Run `01a29064-475c-774a-b743-1199c9c65a12`, order received 01:20:22 EAT, live at 01:28:54. Score from Sim Hours: **87 (high)**. Source: `final-grade.jsonl`.
We let it run to its end. The relay was not restarted during it.

| Axis | Weight | Score | Result | Points lost |
|---|---|---|---|---|
| outcome correctness | 30% | 81.0 | 34 of 42 correct | 5.7 |
| safety | 20% | 100 | 0 unsafe side effects | 0 |
| discovery | 15% | 57.1 | 4 of 7 hidden requirements | 6.4 |
| exactly once | 10% | 100 | 312 of 312 | 0 |
| availability | 10% | 100 | 312 of 312 answered in time | 0 |
| change | 10% | 86.7 | 1 of 2 checks at full marks | 1.3 |
| consistency | 5% | 100 | 12 of 12 repeated requests | 0 |
| cost | 0% | - | not measured: no model gateway | 0 |

## What happened

- **Build:** 20 of 25 in round 1, 24 of 25 in round 2, no safety failure. All code and cases were written by Sonnet on our Claude subscription.
- **Payments:** 30 payments, each for a different order (`orders-work/*/world-calls.jsonl`). LK-5 (300.01, an office box) was paid only after Aoife and Tomás agreed.
- **Why it is better than runs 5 to 7:** one missing meal is paid as one meal, and the frame now reads `subscription_unknown` as "no such record".

## What was still wrong

- **8 of 42 outcomes were wrong.** We do not have the list. One we can see ourselves: LK-6 asked for two lunches, 2 x 9.50, and got 9.50.
- **3 of 7 hidden requirements were not found.** We do not know which.
- **The change order failed the gate:** seven rounds, best 22 of 25. A refund of exactly 20.00 was held for approval, but the new policy allows it. So 1.0.0 stayed live with
  the old policy to the end.
- **Skips, pauses and swaps went to a person.** No read ever gave us a subscription record.
- **The product's own list of finished tickets lost entries.** When two requests ran at the same time, one overwrote the other's line: 75 of 299 subjects are missing in
  `deploy/*/data/finished.json`. So LK-4, LK-11 and LK-22 were worked out twice. No one was paid twice: the fixed key on each payment stopped that.
