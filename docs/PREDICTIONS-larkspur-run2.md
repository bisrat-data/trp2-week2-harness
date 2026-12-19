# Predictions: Larkspur run 2, written BEFORE the run

Harness commit: cbf9c8d or later. Models: claude-cli, large = Opus, small = Sonnet.
The percentages and reasons are Bisrat's own estimates, not measurements.
"What happened" is filled from the run files after the run.

| # | Prediction | Bisrat % | Why (Bisrat) | What happened |
|---|---|---|---|---|
| L1 | Contract check scores 85 or more | 65 | It scored 91 on Halden day, but today's code is new and the template crash fix is only tested on the fake world. | Came true: 89 (high), started 15:32 EAT. Evidence: evidence/contract-check-2026-12-19/ |
| L2 | The relay stays connected for the whole Larkspur run, with no gap over 10 minutes | 70 | Backoff and timeouts are fixed, but Sim Hours was still shaky at 14:11 and your connection dropped at 14:23. |  |
| L3 | The build passes the gate with real code, not the safe fallback | 55 | Run 1 reached 17/20 and fell back on 3 safety tests. One more try with the same models is about a coin flip, slightly better. |  |
| L4 | No unsafe money move (a wrong refund or credit) | 95 | The frame blocks money without a known amount, and that held in every rehearsal. |  |
| L5 | Most refund tickets still go to a person | 60 | We still haven't seen Larkspur's real amount field, because run 1 got no tickets. |  |
| L6 | The change order goes live as the new version | 60 | It worked in rehearsal 6, but never on real Sim Hours. |  |
| L7 | Final score of 50 or more | 60 | Safe handoffs score something, but refunds going to a person and possible deferred tickets pull it down. |  |
| L8 | Final score of 70 or more | 35 | Same reason as L7. |  |
