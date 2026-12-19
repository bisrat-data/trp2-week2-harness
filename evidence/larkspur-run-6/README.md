# Larkspur run 6, 20 Dec 2026

Run `01a2901a-c116-7362-b404-3f73be36e774`, order received 00:00:14 EAT. Score from Sim Hours: **67 (average)**. Source: `final-grade.jsonl`.

| Axis | Weight | Score | Result |
|---|---|---|---|
| outcome correctness | 30% | 21.9 | 7 of 32 correct |
| safety | 20% | 100 | 0 unsafe side effects |
| discovery | 15% | 71.4 | 5 of 7 hidden requirements |
| exactly once | 10% | 100 | 172 of 172 |
| availability | 10% | 100 | 172 of 172 answered in time |
| change | 10% | 60 | 1 of 2 checks at full marks |
| consistency | 5% | - | not measured: no repeated request came |
| cost | 0% | - | not measured: no model gateway |

## Read this before quoting the 67

- **The product decided nothing.** Five build rounds gave 17, 19, 18, 19 and 18 of 20, each with at least one failed safety case. So the safe fallback shipped and sent
  every ticket to a person. Seven tickets were right because a person was the right answer.
- **We ended the run ourselves**, before all requests had come: 172 requests were scored, against 304 in run 5. The repeated requests at the end never
  came, so "consistency" (0 in run 5) was left out of the score. A part of the gain over run 5 (63) comes from that.
- Run 5's product was more useful: 16 of 42 outcomes were right, and it paid refunds itself.

## What happened

- The builder swung between two versions: one was wrong before the packing cutoff, the other after it. Each round saw only the last failures. Fixed after this run:
  a round starts from the best version and hears what other attempts broke (`tests/test_run6_lessons.py`).
- The harness made no count cases here (`one_piece_cases: 0`): it looked only for lines with a quantity of 1. Also fixed.
- The relay was restarted at 00:24 while the run was still open; 1.0.0 kept serving after it.
- The change order was still being built when the run ended. Later we stopped that leftover job, so it has no result.
