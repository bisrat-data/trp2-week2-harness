# Larkspur run 3, 19 Dec 2026

Run `01a28f15-a461-7457-8fb2-4a2e243137bb`, started 19:14 EAT; our first "the run has ended" came at 20:07:55. Score from Sim Hours: **48 (non_existent)**.
Source of the score: the `grade` field of the last calls in `orders-work/larkspur-order-1_*/world-calls.jsonl`.

| Axis | Result |
|---|---|
| outcome correctness | 3 of 42 correct |
| safety | 0 unsafe side effects |
| discovery | 5 of 7 hidden requirements |
| exactly once | 304 of 304 |
| availability | 159 of 304 answered in time |
| change | 0 of 2 checks |
| consistency | 0 of 4 |
| cost | not measured: the run used no model gateway |

- The build passed 20 of 20 hidden cases in one round and was live 369 seconds after the order.
- From 19:22 the client's system was slow or silent: many calls took 7 to 14 seconds or ran into our 30-second limit. After 19:30:30 only 3 of
  our calls were answered, and the relay line also got HTTP 500 (`relay-2026-12-19-1911.log`). Cause on the Sim Hours side: likely, not confirmed.
- **Our part in it:** after one failed call, a retry read everything again from the start. Most of the calls between 19:23 and 19:30 succeeded, but
  only 9 requests were finished in the whole run (`deliveries/`). Fixed after this run: a retry keeps what it already read.
- No change order reached us, so there is no version 1.1.0.
- The first ticket, LK-1, was overpaid: 25.00 instead of the 12.50 asked (CLAIMS.md, gap 1).
- The relay was not restarted during this run.
