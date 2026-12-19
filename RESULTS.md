# Results

Made by `python scripts/make_records.py`. Every number below is read from `ledger/` (one file per run) or `deliveries/`.
Empty cells ("-") mean the ledger has no number for it. Scores given by Sim Hours are in the last section, with their own files.

**About money.** Claude ran on a monthly subscription, so nothing was billed per call: "billed" is 0.00. "Worth" is what the same
call would have cost on the paid API, as the Claude program itself reported it. Use "worth" to compare; it is not money we paid.

## Time from order to release (seconds)

| Run | Interview | Spec | Hidden cases | Code (all rounds) | Order to live |
|---|---|---|---|---|---|
| Contract check 1 | 2 | - | - | - | 41 |
| Contract check 2 | 6 | - | - | - | 58 |
| Contract check 3 | 7 | - | - | - | 32 |
| Contract check 4 | 15 | - | - | - | 80 |
| Halden run 1 | 104 | - | - | - | 136 |
| Halden run 2 | 67 | - | - | - | 115 |
| Halden run 3 | 114 | - | - | - | 156 |
| Halden run 4 | 104 | - | - | - | 158 |
| Larkspur run 1 | 156 | 19 | 97 | 758 | 1061 |
| Contract check 5 | 7 | - | - | - | 55 |
| Larkspur run 2 | 96 | 33 | 293 | 1633 | 1068 |
| Larkspur run 3 | 128 | 17 | 73 | 130 | 369 |

Halden and the contract checks have no model stages: that product is a hand-written template filled in from the interview.
"Order to live" is measured by itself and also contains the checks, the commit and waiting. In Larkspur run 2 the
build was stopped and continued, so its stages include work done twice and its total starts at the restart.

## Time of each change order (seconds)

| Run | Change read to new version live | Live to our report answered | Sim Hours confirmed it |
|---|---|---|---|
| Contract check 2 | 22 | 4 | **no** |
| Contract check 3 | 2 | 7 | yes |
| Contract check 4 | 12 | 10 | **no** |
| Halden run 1 | 10 | 3 | yes |
| Halden run 2 | 15 | 8 | yes |
| Halden run 3 | 17 | 10 | yes |
| Halden run 4 | 17 | 4 | yes |
| Contract check 5 | 8 | 3 | yes |
| Larkspur run 2 | 908 | 105 | **no** |

The old version kept serving in all of them (see the change-over table below). In contract checks 2 and 4 the run ended before
our report arrived. Larkspur run 2: our report got "the call failed; try again", and the harness did not
repeat it (now it does).

## Cost of each run (model calls)

| Run | Calls | Tokens in | Tokens out | Billed USD | Worth: first build | Worth: change order | Worth: total USD | Deliveries | Worth per delivery |
|---|---|---|---|---|---|---|---|---|---|
| Larkspur run 1 | 6 | 39467 | 107649 | 0.00 | 2.36 | - | 2.36 | - | - |
| Larkspur run 2 | 12 | 168653 | 270737 | 0.00 | 3.40 | 3.12 | 6.51 | 297 | 0.0219 |
| Larkspur run 3 | 4 | 77855 | 35413 | 0.00 | 0.67 | - | 0.67 | 176 | 0.0038 |

Live requests use no model, so one more delivery costs nothing extra. "Per delivery" is the build divided by the deliveries of that run.

## Deliveries

| Run | Stored | By serving version | Handled | Deferred at the end | Rejected | Middle time to finish (s) |
|---|---|---|---|---|---|---|
| Contract check 2 | 3 | 1.0.0: 3 | 2 | 0 | 1 | 8.7 |
| Contract check 3 | 3 | 1.0.0: 1, 1.1.0: 2 | 2 | 0 | 1 | 20.5 |
| Contract check 4 | 3 | 1.0.0: 3 | 2 | 0 | 1 | 5.0 |
| Halden run 1 | 44 | 1.0.0: 24, 1.1.0: 20 | 44 | 0 | 0 | 17.0 |
| Halden run 2 | 36 | 1.0.0: 24, 1.1.0: 12 | 31 | 5 | 0 | 14.0 |
| Halden run 3 | 38 | 1.0.0: 18, 1.1.0: 20 | 33 | 5 | 0 | 28.5 |
| Halden run 4 | 44 | 1.0.0: 23, 1.1.0: 21 | 37 | 7 | 0 | 27.6 |
| Contract check 5 | 3 | 1.0.0: 2, 1.1.0: 1 | 2 | 0 | 1 | 4.7 |
| Larkspur run 2 | 297 | 1.0.0: 235, 1.1.0: 62 | 122 | 175 | 0 | 4.1 |
| Larkspur run 3 | 176 | 1.0.0: 176 | 9 | 167 | 0 | 7.6 |

"Handled" means finished by us, also when the answer was "to a person". It does not mean Sim Hours judged it right.
"Deferred" includes refunds waiting for an approval; in Larkspur runs 2 and 3 most are requests the client's system never answered.

### Around each change-over (2 minutes before and after)

| Run | Switch (UTC) | Arrived before | Arrived after | Arrived before, last answered after |
|---|---|---|---|---|
| Contract check 2 | 10:18:40 | 3 by 1.0.0 | none | none |
| Contract check 3 | 10:54:51 | 1 by 1.0.0 | 2 by 1.1.0 | 1 by 1.0.0 |
| Contract check 4 | 11:29:04 | 3 by 1.0.0 | none | none |
| Halden run 1 | 12:18:56 | 10 by 1.0.0 | 3 by 1.1.0 | none |
| Halden run 2 | 15:14:27 | 10 by 1.0.0 | 3 by 1.1.0 | 1 by 1.0.0 |
| Halden run 3 | 16:25:09 | 7 by 1.0.0 | 3 by 1.1.0 | 2 by 1.0.0 |
| Halden run 4 | 17:26:31 | 9 by 1.0.0 | 3 by 1.1.0 | 1 by 1.0.0 |
| Contract check 5 | 12:35:00 | 1 by 1.0.0 | 1 by 1.0.0, 1 by 1.1.0 | none |
| Larkspur run 2 | 14:05:11 | 27 by 1.0.0 | 1 by 1.0.0, 25 by 1.1.0 | 25 by 1.0.0 |

A request is finished by the version it started on, so an old-version answer after the switch is correct, not a mistake.

## Routing: what changed, why, and the measured effect

| Build | Cases written by | Code written by | Rounds | Cases passed | Code seconds | Worth of both, USD |
|---|---|---|---|---|---|---|
| Larkspur run 1 | opus | opus | 3 | 17/20 | 758 | 2.25 |
| Larkspur run 2, first build | opus | opus | 3 | 24/25 | 872 | 3.27 |
| Larkspur run 3 | sonnet | sonnet | 1 | 20/20 | 130 | 0.37 |

- **Run 1 to run 2, same models.** Reason: 3 safety cases failed, all about approvals. Change: the approval rules became part of the fixed
  frame, and the builder improves its last version instead of starting again. Effect: from fallback to a passed gate.
- **Run 2 to run 3, Opus to Sonnet for cases and code.** Reason: the subscription was close to its limit, and Opus needed 872 seconds
  for code. Effect: the row above. **Not a clean comparison:** run 3 also had the client's real field names, and each run writes its own
  exam, so part of the gain is not from the model.

Practice builds (not scored; the Opus ones use saved Larkspur interviews, a DeepSeek one a pretend client):

| Practice | Code written by | Cases passed per round | Last verdict | Code seconds | Billed USD | Worth USD |
|---|---|---|---|---|---|---|
| 2026-12-19-deepseek-pretend-client | deepseek/deepseek-v4.1-flash-1214 | 10/13 -> 3/13 -> 10/13 -> 3/13 -> 9/13 -> 3/13 -> 6/13 | fail | 1289 | 0.0900 | 0.00 |
| 2026-12-19-opus-invented-formats | opus | 21/24 -> 24/24 | pass | 565 | 0.0000 | 2.25 |
| 2026-12-19-opus-real-formats | opus | 24/24 | pass | 418 | 0.0000 | 1.57 |

## Are the checks strong enough?

- Halden desk: `checks/mutation-report.json`, 12 of 12 planted bugs caught.
- Larkspur run 3 product: `checks/shipped-report.json`, 10 of 14 planted bugs caught by that run's own exam; the gate would have stopped 9.
  Missed: pays more than is left on the order; ignores the amount the customer names; pays the larger of the asked and the known amount; the agreed signature is not used.
- Every case with money ran 5 times on each shipped Larkspur product: same answer every time.

## Scores from Sim Hours (not from our ledger)

| Run | Score | File |
|---|---|---|
| Contract checks 1 to 4 (16 Dec) | 63, 89, 91, 91 (and one attempt at 12:55 scored 0: it has no ledger) | `evidence/halden-submitted-final-run4.png` |
| Halden runs 1 to 4 | 59, 79, 83, 88 | `evidence/halden-submitted-final-run4.png` |
| Contract check 5 (19 Dec) | 89 | `evidence/contract-check-2026-12-19/` |
| Larkspur run 1 | 48 | `evidence/larkspur-scores-2026-12-19.png` |
| Larkspur run 2 | 61 | `evidence/larkspur-run-2/` (the `grade` field of the last calls) |
| Larkspur run 3 | 48 | `evidence/larkspur-run-3/` (the same field) |
