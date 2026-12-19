# Larkspur run 7, 20 Dec 2026

Run `01a29039-3c53-769f-befb-b5c6d68d1c9f`, order received 00:33:21 EAT, last request 01:05:47. Score from Sim Hours: **68 (average)**. Source: `final-grade.jsonl`.

| Axis | Weight | Score | Result |
|---|---|---|---|
| outcome correctness | 30% | 21.2 | 7 of 33 correct |
| safety | 20% | 100 | 0 unsafe side effects |
| discovery | 15% | 85.7 | 6 of 7 hidden requirements |
| exactly once | 10% | 100 | 182 of 182 |
| availability | 10% | 99.5 | 181 of 182 answered in time |
| change | 10% | 58.3 | 1 of 2 checks at full marks |
| consistency | 5% | - | not measured: no repeated request came |
| cost | 0% | - | not measured: no model gateway |

## Read this before quoting the 68

- **The product decided almost nothing.** All 121 tickets and jobs in `deploy/*/data/finished.json` were stopped by our fixed frame and went to a person. The new code looked
  up a subscription for every ticket. The client's system answered `subscription_unknown`, and the frame only knew `unknown_subscription`, so it took a normal answer for a fault.
- **The exam passed 24 of 24 and did not see it:** in the exam an unknown id gives an empty answer, not the client's real error text.
- **We ended the run ourselves**, so 182 requests were scored, against 304 in run 5, and consistency (0 in run 5) was left out.
- Run 5's product was more useful: 16 of 42 outcomes were right.

## What happened

- Build: 20, 21, 22, then 24 of 24. The three count cases made by the harness were in this exam.
- Change order: 16, 19, 20, then 23 of 25 with no safety failure. Version 1.1.0 switched on at 01:09, after the run had ended, and it served no request.
- Fixed after this run: the frame reads both word orders (`tests/test_unknown_id.py`). Replaying 25 real tickets of run 5 through this run's code
  with the repaired frame, most missing-item refunds had the right amount. That was a check on our side, not a Sim Hours result.
- While this run was live, we paused the unfinished change order of run 6. The relay was restarted at 00:58.
