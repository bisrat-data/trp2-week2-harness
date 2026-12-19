# Claims

Written 19 Dec 2026. Each claim names the file that shows it. The known gaps come after the claims, then a note for the client.
Three Larkspur runs are closed. Run 2 has the best score we have a file for: 61. Run 3 scored 48.

## What we claim

| # | Claim | Where to see it |
|---|---|---|
| 1 | For an unknown client the harness itself asks the questions, writes the rules, the hidden cases and the product code, and releases it. Nobody typed a client rule or an answer. | `conversations/prod-larkspur-*/`, `molds/`, `harness/pipeline.py` |
| 2 | Every rule and number in a mold names who said it. What nobody said is listed under `defaults_to_confirm`. Every question has its reason (`why`) | `molds/`, `conversations/` |
| 3 | Each Halden and Larkspur release commit was made by the bot, names its issue and run, and has a row in the ledger with the same hash. | RELEASES.md, `python scripts/make_records.py --check` |
| 4 | A version ships real decisions only after a gate. In Larkspur run 1 the build failed three times (17 of 20), so the safe fallback shipped. | `ledger/gates/01a28a44*`, `ledger/01a28a44*` |
| 5 | The builder never sees the hidden cases, only the name and reason of a failure. | `feedback_for_builder` in `harness/agent_build.py` |
| 6 | Change orders switched without stopping the old version. Each request names the version that served it. | RESULTS.md "Around each change-over", `deliveries/` |
| 7 | Larkspur run 2: 0 unsafe side effects, 307 of 307 exactly once. Its outcomes were poor: 6 of 42 correct, score 61. | `evidence/larkspur-run-2/README.md` |
| 8 | Larkspur run 3: 0 unsafe side effects, 304 of 304 exactly once. Its outcomes were poor: 3 of 42 correct, 159 of 304 answered in time. | `evidence/larkspur-run-3/README.md` |
| 9 | Planted bugs caught: 12 of 12 in the Halden desk, only 10 of 14 in the Larkspur run 3 product. | `checks/mutation-report.json`, `checks/shipped-report.json` |

## Known gaps

### Wrong or weak results

1. **Run 3 paid one customer too much.** The first ticket, LK-1, asked for 12.50 for one missing meal. The product paid 25.00, for two.
   The generated code only understood an amount written with a euro sign. Evidence: `evidence/larkspur-run-3/deploy/*/data/decisions.jsonl`.
   A check in the fixed frame against this is written and tested on our side, but it is not in the release of run 3.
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

   R10, R12 and R13 depend mostly on the fixed frame and the harness, which have their own tests in `tests/`. Those do not test this client's rules.
4. **In run 2 the product could not read real orders.** The exam had used invented field names, so 24 of 25 cases passed and
   the tickets still went to a person. See "Field names" below.
5. **Most requests of runs 2 and 3 were never finished**: 175 of 297 in run 2, 167 of 176 in run 3 (`deliveries/`). The client's system
   stopped answering. We think this started on the Sim Hours side (not confirmed). In run 2 our own retries made it worse: up to 82 open calls
   (count them in `evidence/larkspur-run-2/orders-work/*/world-calls.jsonl`).
   Since run 3 at most 6 are open, and in an outage one test call goes out at a time. The price: requests that might have worked also wait.
   In run 3 our retry also started every request again from the first read, so many good answers were wasted
   (`evidence/larkspur-run-3/README.md`). The fix came after run 3.
6. **Run 2's change order scored 0.** Version 1.1.0 was live at 17:05:11 EAT, but our report got "the call failed; try again" and the harness did not repeat it. Now it does.
   That change took 15 minutes from reading to live, because the code is written again and may need three rounds.

### Records with holes

7. **Run 1 received no customer requests**, and we saved no file with its score, so RESULTS.md gives none.
8. **Run 2's gate files for version 1.0.0 are lost.** The change order wrote its files under the same names. The ledger row and the exam remain.
   We ran that exam again on the released product: 24 of 25, the same result (`checks/shipped-report.json`).
9. **Costs are not bills.** Claude ran on a subscription. "Worth" in RESULTS.md is what the Claude program says the API would have cost.
   Sim Hours did not measure cost, because we do not use its model gateway.
10. **Two Halden commits say `issue #pending`** (runs 3 and 4), and three contract-check versions never reached a product repository,
    because GitHub answered too slowly. RELEASES.md names them.

### Limits of the design

11. **The Halden desk is a template written by hand.** The interview fills in its numbers. Only Larkspur products have code written by the harness.
12. **The same spec feeds the exam and the code.** A rule the interview missed is missing in both. In run 3 both were also written by the same model, Sonnet.
13. **A missed answer stays missed.** In run 3 the harness asked everyone "What do we do when a whole order never arrives?". Nobody gave a useful answer.
    Such tickets go to a person.
14. **Never seen:** the fields of a real subscription record. So skips, pauses and swaps are the least certain part. In run 2 all of these went to a person or got a question.
15. **A change order interrupted by a restart is not continued.** New builds and live requests are.
16. **One laptop runs everything.** If it stops, requests wait.
17. **The sandbox run was not done** (it was cancelled for this week). `harness/sandbox.py` and the Dockerfile are kept but not proven there.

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

## Note for the client (Larkspur Pantry)

**You can rely on:** refunds of 300.00 euro or more wait for Aoife. Refunds and changes on office orders wait for Tomás. A repeated request does not pay twice.
When something is unclear, a person gets the ticket and no money moves.

**Do not rely on yet:** the exact amount of small refunds, and skips, pauses and swaps.

**Our advice:** use it first for sorting tickets, asking for photos and preparing refunds, and let a person confirm every refund.
Let it pay alone only after the amount check (gap 1) is released and a week of refunds has been compared by hand.

**Please decide:**

1. What do we do when a whole order never arrives?
2. Who approves when Aoife or Tomás is away?
3. Is there a limit on refunds per customer, or a last day to report a spoiled item?

All other assumptions are under `defaults_to_confirm` in `molds/prod-larkspur-order-1-01a28f15-1.0.0.json`.
