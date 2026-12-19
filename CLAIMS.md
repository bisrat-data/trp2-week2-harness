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

## Known gaps

- A change order that is interrupted by a restart is not continued. Only new builds and live requests are.
