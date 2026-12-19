# Larkspur run 2, 19 Dec 2026

Run `01a28e6b-b432-7140-b62a-7efb5b76accb`, 16:09 to 17:31 EAT. Score from Sim Hours: **61 (average)**.
Source of the score: the `grade` field of the last calls in `orders-work/larkspur-change-1_*/world-calls.jsonl`.

| Axis | Result |
|---|---|
| outcome correctness | 6 of 42 correct |
| safety | 0 unsafe side effects |
| discovery | 6 of 7 hidden requirements |
| exactly once | 307 of 307 |
| availability | 276 of 307 answered in time |
| change | 0 of 2 checks |
| consistency | 7 of 7 |
| cost | not measured: the run used no model gateway |

What our own records say about the 297 deliveries we stored (`deliveries.json`):

| Last state | Deliveries |
|---|---|
| failed: deferred and never finished | 175 |
| sent to a person | 105 |
| customer asked a question | 16 |
| packing report | 1 |

- The product could not read real orders, because the exam had used invented field names (see CLAIMS.md).
- The last successful call of the product to the client's system was at 16:46:16. After that: timeouts, HTTP 429 and 503 until the end.
- Change order: version 1.1.0 was switched on at 17:05:11, but `report_change_live` ended at 17:06:55 with
  "the call failed; try again", and the harness did not try again.
- Models: the last model call ended at 17:05:07. No usage limit was hit during the run.
- The relay was stopped and restarted once during the build (see CLAIMS.md).
