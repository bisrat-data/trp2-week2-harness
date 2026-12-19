# Claims

Draft, 19 Dec 2026. More claims are added after the Larkspur runs. Each claim names the file that shows it.

## Larkspur run 2: we restarted the harness during the build

Run `01a28e6b-b432-7140-b62a-7efb5b76accb`, order `larkspur-order-1`, started 16:09 EAT on 19 Dec 2026.

- **What happened.** We stopped the relay at about 16:12 EAT, while the product was being built. Nothing had been released and no customer request had been served.
- **Why.** Reading the interview, we saw that the harness had asked Róisín about approvals but had not asked Aoife.
  From run 1 we knew that Aoife approves refunds of 300.00 euro or more. Without that answer the product could have paid large refunds without asking.
- **What we changed in the harness.**
  1. It now asks every person the same three general questions: what needs your approval, which cases should come to you, how should replies be signed (`CORE_QUESTIONS` in `harness/pipeline.py`).
  2. After a restart it continues an unfinished build and keeps the answers already given (`resume_orders` in `harness/pipeline.py`).
  3. More of the interview text now reaches the model that writes the rules, so late answers are not cut off (`harness/agent_build.py`).
- **What we did not do.** Nobody typed an answer, a rule or product code by hand. The harness asked the questions itself, in the same run.
  The questions and answers are in `conversations/prod-larkspur-order-1-01a28e6b/`.
- **What this means for the result.** Run 2 was not hands-off from start to finish: people chose to stop it and improve the harness, using what run 1 had taught us.

## Larkspur run 3 uses record formats learned in run 2

- In run 2 the product passed 24 of 25 hidden cases, but the examiner had guessed the field names, so it could not read the real orders.
- The harness now learns field names and formats from its own earlier live runs (`harness/formats.py`, result in `knowledge/formats/`).
  It stores no customer value, and `tests/test_formats.py` checks that.
- So run 3 is not a first meeting with this client. For a client never served before, there are no learned formats and the old weakness remains.
- We also looked at run 2's real tickets, and replayed its recorded answers offline through a practice build. No ticket text or expected answer was put into the harness.

## Run 2's change order was switched on, but never confirmed to Sim Hours

Version 1.1.0 went live at 17:05:11. `report_change_live` then got "the call failed; try again", and the harness stopped trying. Sim Hours scored the change 0.
The harness now repeats that call (`is_server_trouble` in `harness/world.py`). Evidence: `evidence/larkspur-run-2/`.

## From run 2 into run 3: one general rule, one general question, calmer retries

- While replaying run 2's records we saw a practice build refund one item twice, because the customer named it by kind and by name.
  Every builder and examiner now gets a general rule: never pay more than the customer asked for, and count one item once (`harness/agent_build.py`).
- The harness now also asks every person: "What do we do when a whole order never arrives?" (`CORE_QUESTIONS`). The answer must come from the client.
- From 16:46 to the end of run 2 the client's system did not serve our calls. It began while we sent about one ticket every 12 seconds, so we think the cause was
  on the Sim Hours side (not confirmed). Our own retries then made it worse: up to 82 calls open at once. Now at most 6 are open, and during an outage only one test call goes out at a time.

## Run 3 models

Sonnet for every stage, through the Claude subscription. If that reaches its usage limit, the harness uses Sonnet through the tutors' OpenRouter key up to 2.30 USD,
then the free GLM model (`harness/models.py`, tested in `tests/test_usage_limit.py`). The ledger of each run names the model of every call.

## Known gaps

- A change order that is interrupted by a restart is not continued. Only new builds and live requests are.
