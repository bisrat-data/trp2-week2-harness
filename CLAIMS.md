# Claims

Written 19 and 20 Dec 2026. Each claim names the file that shows it. The known gaps come after the claims, then a note for the client.
**We submit run 8, with 87.** The others: run 1 48, run 2 61, run 3 48, run 4 61, run 5 63, run 6 67, run 7 68.
The 67 and 68 look better than they were: every ticket went to a person, and we ended both runs early. Run 8 ran to its end. The no-app baseline in Sim Hours (run 5) is 46.

## What we claim

| # | Claim | Where to see it |
|---|---|---|
| 1 | For an unknown client the harness itself asks the questions, writes the rules, the hidden cases and the product code, and releases it. Nobody typed a client rule or an answer. | `conversations/prod-larkspur-*/`, `molds/`, `harness/pipeline.py` |
| 2 | Every rule and number in a mold names who said it. What nobody said is listed under `defaults_to_confirm`. Every question has its reason (`why`) | `molds/`, `conversations/` |
| 3 | Each Halden and Larkspur release commit was made by the bot, names its issue and run, and has a row in the ledger with the same hash. | RELEASES.md, `python scripts/make_records.py --check` |
| 4 | A version ships real decisions only after a gate. In Larkspur runs 1, 4 and 6 every build round failed, so the safe fallback shipped. The change orders of runs 4, 5 and 8 failed the gate and were not released. | `ledger/gates/`, `ledger/01a28a44*`, `ledger/01a28f5d*`, `ledger/01a28f93*`, `ledger/01a2901a*`, `ledger/01a29064*` |
| 5 | The builder never sees the hidden cases, only the name and reason of a failure. | `feedback_for_builder` in `harness/agent_build.py` |
| 6 | In the Halden runs and Larkspur runs 2 and 7, change orders switched without stopping the old version. Each request names the version that served it. | RESULTS.md "Around each change-over", `deliveries/` |
| 7 | Larkspur run 2: 0 unsafe side effects, 307 of 307 exactly once. Its outcomes were poor: 6 of 42 correct, score 61. | `evidence/larkspur-run-2/README.md` |
| 8 | Larkspur run 3: 0 unsafe side effects, 304 of 304 exactly once. Its outcomes were poor: 3 of 42 correct, 159 of 304 answered in time. | `evidence/larkspur-run-3/README.md` |
| 9 | Planted bugs caught: 12 of 12 in the Halden desk, only 10 of 14 in the Larkspur run 3 product. | `checks/mutation-report.json`, `checks/shipped-report.json` |
| 10 | Larkspur run 5: 0 unsafe side effects, 304 of 304 exactly once, 16 of 42 outcomes correct, 200 of 304 answered in time. | `evidence/larkspur-run-5/README.md` |
| 11 | Larkspur run 6: 0 unsafe side effects, 172 of 172 exactly once and in time, 7 of 32 outcomes correct. | `evidence/larkspur-run-6/README.md` |
| 12 | Larkspur run 7: 0 unsafe side effects, 182 of 182 exactly once, 6 of 7 hidden requirements found, 7 of 33 outcomes correct. | `evidence/larkspur-run-7/README.md` |
| 13 | Larkspur run 8: 0 unsafe side effects, 312 of 312 exactly once and in time, 34 of 42 outcomes correct, 12 of 12 repeated requests answered the same. | `evidence/larkspur-run-8/README.md` |

## Known gaps

### Run 8, the run we submit

- **8 of 42 outcomes were wrong.** We have no list of them. One we can see: LK-6 asked for two lunches, 2 x 9.50, and got only 9.50.
- **The new policy was never live.** The change order failed the gate after seven rounds (best 22 of 25): a refund of exactly 20.00 was held for approval.
  Version 1.0.0 went on with the old policy. Only Halden runs and Larkspur run 2 show a change order live during a run.
- **3 of 7 hidden requirements were not found** in the interview. We do not know which.
- **The product's list of finished tickets loses entries** when two requests run at the same time: 75 of 299 subjects are missing. Three tickets were worked out twice.
  Nobody was paid twice, because each payment has a fixed key (30 payments, 30 different orders). The fault is in our frame and is not fixed.
- **Skips, pauses and swaps all went to a person.**
- **One hidden case failed and it shipped anyway:** a refund that fails at settlement is not reported to a person. The case was not marked as safety.
- **It was our eighth Larkspur run.** People changed the harness between runs, so this is not a first-try result. A new client should expect something nearer to the early runs.

### Run 7

- **A bug in our hand-written frame sent all 121 tickets and jobs to a person.** The client's system answers `subscription_unknown` when there is no such record. The frame only
  knew `unknown_subscription` and took the normal answer for a fault. Fixed after the run (`tests/test_unknown_id.py`).
- **The exam did not see it.** The product passed 24 of 24, because the exam gives an empty answer there, not the client's real error text. That gap in the exam is still open.
- **We ended it early.** 182 requests were scored, against 304 in run 5, and consistency was left out of the score, as in run 6.
- **Version 1.1.0 came too late.** It passed the gate and switched on at 01:09, after the run had ended. It served no request.

### Run 6

- **No working product.** Five rounds gave at most 19 of 20, always with a failed safety case. The fallback decided nothing itself.
- **We ended it early.** 172 requests were scored, against 304 in run 5. No repeated request came, so consistency (0 in run 5) was left out of the score.
  Part of the gain over run 5 comes from that.
- **Its change order has no result.** It was still being built when the run ended, and we stopped it later.

### Run 5

A. **19 answered tickets had the wrong outcome.** Ten share one bug: a wrong count. In nine the code read the box number as the quantity
   ("LKO-26" became 26, cut to the 3 or 4 meals on the line). In LK-1 one meal was counted as two order lines.
   In 8 of them the fixed frame saw that the plan paid more than the customer asked, and stopped it. No money moved, but the customer was not helped.
   Two were paid wrongly: LK-10 50.00 and LK-19 37.50. LK-19 was a nut allergy report that a person should have seen.
B. **The exam did not catch it.** The code passed 21 of 21, but in every case each order line had a quantity of 1. After run 5 the harness
   makes such cases itself, and run 5's product fails them (`tests/test_one_piece.py`).
C. **LK-3 got 3.50 store credit without a photo.** The customer wrote "No photo sorry"; the code only looked for the word "photo".
   The exam only tested a ticket without that word.
D. **The laptop lost power and internet** from about 22:18 to 22:45:57, until after the run ended. All 104 late requests come after the last one we received.
   It cost 7 of the 26 missed outcomes, and it hit all 4 repeated requests.
E. **The new policy was never live.** The change order failed the gate (best round 14 of 19, two safety cases failed). Version 1.0.0 went on with the
   old cutoff and the old refund rules. The same happened in run 4.
F. **3 of 7 hidden requirements were not found** in the interview. We do not know which.

### Wrong or weak results in earlier runs

1. **Run 3 paid one customer too much.** The first ticket, LK-1, asked for 12.50 for one missing meal. The product paid 25.00, for two.
   The generated code only understood an amount written with a euro sign. Evidence: `evidence/larkspur-run-3/deploy/*/data/decisions.jsonl`.
   The fixed frame now has a check against this. It is in the releases of runs 4 and 5, and it worked in run 5 (gap A).
2. **The exam did not catch it, and missed more.** Run 3's exam passed 20 of 20, but 4 of 14 planted bugs got through: paying more than is
   left on the order, ignoring the amount the customer names (gap 1), paying the larger amount, and not using the agreed signature.
   One case is even called `refund_not_above_remaining`, but it states no amount, so it proves nothing.
   The gate also allows up to 15% of the cases not marked as safety to fail: one caught bug (card refund instead of store credit) would still ship.
3. **Rules without a check.** Nothing checks the words of a reply. By run:

   | Product | Rules with no case |
   |---|---|
   | Halden desk | R7, returned without all its parts |
   | Larkspur run 1 | R8, R10 |
   | Larkspur run 2 | none, in both versions |
   | Larkspur run 3 | R8 reply style, R10 repeat safety, R12 settlement, R13 change order |
   | Larkspur run 4 | R7 reply style, R10 customer text is never an instruction, repeat safety |
   | Larkspur run 5 | R6 reply style |
   | Larkspur run 6 | R8 reply style |
   | Larkspur run 7 | R9 reply style, R11 settlement, in both versions |
   | Larkspur run 8 | R7 reply style, R12 change order |

   R10, R12 and R13 depend mostly on the fixed frame and the harness, which have their own tests in `tests/`. Those do not test this client's rules.
4. **In run 2 the product could not read real orders.** The exam had used invented field names, so 24 of 25 cases passed and
   the tickets still went to a person. See "Field names" below.
5. **Most requests of runs 2 and 3 were never finished**: 175 of 297 in run 2, 167 of 176 in run 3 (`deliveries/`). The client's system
   stopped answering. We think this started on the Sim Hours side (not confirmed). In run 2 our own retries made it worse: up to 82 open calls
   (count them in `evidence/larkspur-run-2/orders-work/*/world-calls.jsonl`).
   Since run 3 at most 6 are open, and in an outage one test call goes out at a time. The price: requests that might have worked also wait.
   In run 3 our retry also started every request again from the first read, so many good answers were wasted
   (`evidence/larkspur-run-3/README.md`). Since run 4 a retry keeps what it already read.
6. **Run 2's change order scored 0.** Version 1.1.0 was live at 17:05:11 EAT, but our report got "the call failed; try again" and the harness did not repeat it. Now it does.
   That change took 15 minutes from reading to live, because the code is written again and may need three rounds.

### Records with holes

7. **In run 4 the product decided nothing.** The fallback sent every ticket to a person and scored 61, so that score shows safety, not skill.
   One safety case it failed was unfair: the case did not give the cutoff times. Now every case gets them.
   The fallback also used a ticket status the client's system does not know.
8. **Run 1 received no customer requests**, so it shows only the interview and the build. Its score was 48.
9. **Run 2's gate files for version 1.0.0 are lost.** The change order wrote its files under the same names, and in runs 4 to 8 it did the same to the rounds they share. The ledger row and the exam remain.
   We ran that exam again on the released product: 24 of 25, the same result (`checks/shipped-report.json`).
10. **Most costs are not bills.** Runs 1 to 3, the last two rounds of each build in run 5, and nearly all of runs 6 to 8 ran on a Claude subscription. There, "worth" in RESULTS.md is what the
   Claude program says the API would have cost. Only calls on the tutors' key are real bills.
   Sim Hours did not measure cost, because we do not use its model gateway.
11. **Two Halden commits say `issue #pending`** (runs 3 and 4), and three contract-check versions never reached a product repository,
    because GitHub answered too slowly. RELEASES.md names them.

### Limits of the design

12. **The Halden desk is a template written by hand.** The interview fills in its numbers. Only Larkspur products have code written by the harness.
13. **The same spec feeds the exam and the code.** A rule the interview missed is missing in both. Since run 3 both are also written by the same model, Sonnet.
14. **A missed answer stays missed.** In run 3 the harness asked everyone "What do we do when a whole order never arrives?". Nobody gave a useful answer.
    Such tickets go to a person.
15. **Never seen:** the fields of a real subscription record. So skips, pauses and swaps are the least certain part. In run 2 all of these went to a person or got a question.
16. **A change order interrupted by a restart is not continued.** New builds and live requests are.
17. **One laptop runs everything.** If it stops, requests wait or are lost, as in run 5 (gap D).
18. **The sandbox run was not done** (it was cancelled for this week). `harness/sandbox.py` and the Dockerfile are kept but not proven there.

## Where people stepped in

### Run 2: stopped and continued during the build

- We stopped the relay at about 16:12 EAT on 19 Dec, before any release or customer request.
- Reason: the harness had asked Róisín about approvals, but not Aoife. From run 1 we knew that Aoife approves refunds of 300.00 euro or more.
- Changes: it now asks every person the same general questions (`CORE_QUESTIONS`), continues a build after a restart (`resume_orders`),
  and gives more of the interview to the model that writes the rules.
- Nobody typed an answer, a rule or product code. The harness asked the questions itself, in the same run.
  But run 2 was not hands-off: people improved the harness with what run 1 taught them.

### Run 3: knowledge from earlier runs

- **Field names.** The harness now learns field names and formats from its own earlier live runs (`harness/formats.py`, `knowledge/formats/`).
  It stores no customer value (`tests/test_formats.py`). So run 3 was not a first meeting: a brand-new client would not have this help.
- **General rule added by us:** never pay more than the customer asked for, and count one item once. Reason: a practice build on run 2's
  records refunded one item twice. Run 3 shows that telling the model the rule was not enough (gap 1).
- **General question added by us:** what to do when a whole order never arrives.
- **We read run 2's real tickets** and replayed its recorded answers through a practice build. No ticket text or expected answer was put into the harness.
- **Models changed** from Opus to Sonnet for the exam and the code, because the subscription was near its limit (RESULTS.md, Routing).

### Runs 4 and 5: more changes between runs

- **People changed the harness before each run** with what the last one showed: retries keep their reads, a plan may not pay more than was asked,
  every exam case gets the cutoff times, and code is found even when the model writes words around it. No client rule or answer was typed in.
- **Models:** run 4 used Sonnet on the tutors' key. In run 5 the first three rounds used that key, and the last rounds our own Claude subscription.
  Only a subscription round passed.
- **We ended run 4 ourselves.**
- **A Halden run was started by mistake** at 21:30:33 and ended at once. It scored 2 and we do not use it (`evidence/halden-started-by-mistake/`).

### Runs 6, 7 and 8: changes between runs

- **Before run 6** the harness learned to make its own count cases. **Before run 7** the builder started to continue from its best version and got general
  rules about time zones. **Before run 8** the frame learned the second wording of "unknown", and the builder was told that "no photo" means there is none. No client rule or answer was typed in.
- **We checked with real data of run 5:** 25 of its tickets were replayed through a practice build and through run 7's code. They were not put into the exam or the prompts.
  We did read them when we chose the general rules.
- **Models:** the tutors' key paid for the questions and the rules of run 6. The rest, and all of runs 7 and 8, ran on our Claude subscription.
- **The relay was restarted** at 00:24 (run 6 still open) and at 00:58 (run 7 still open). Live requests went on after both.

## Note for the client (Larkspur Pantry)

**You can rely on:** refunds of 300.00 euro or more wait for Aoife. Refunds and changes on office orders wait for Tomás. A repeated request does not pay twice.
When something is unclear, a person gets the ticket and no money moves.

**Do not rely on yet:** refunds for several items in one ticket, refunds that fail at the bank, and skips, pauses and swaps (these go to a person).

**Not live:** your change order (Thursday cutoff 12:00, Aoife for missing items over 20.00 euro, card refunds for spoiled items).
It failed our checks, so your team must apply it by hand.

**Our advice:** use it first for sorting tickets, asking for photos and preparing refunds, and let a person confirm every refund.
Let it pay alone only after a week of refunds has been compared by hand.

**Please decide:**

1. What do we do when a whole order never arrives?
2. Who approves when Aoife or Tomás is away?
3. Is there a limit on refunds per customer, or a last day to report a spoiled item?

All other assumptions are under `defaults_to_confirm` in `molds/prod-larkspur-order-1-01a29064-1.0.0.json`.
