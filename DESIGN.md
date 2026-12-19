# Design

How the harness works, why, and where it stops holding. Times, costs and scores are in RESULTS.md. Known gaps are in CLAIMS.md.

## The path of an order

```
Sim Hours -> relay -> front door -> interview -> spec (mold) -> hidden cases -> code -> gate -> release -> live
                          |                                          ^           |
                          |                                          +-- names and reasons of failures only
                          +-- live requests -> the version that is live -> the client's systems
```

**Front door.** Our laptop has no public address, so `relay.py` fetches letters from Sim Hours and posts the answers
back. Sim Hours can call four tools: `describe`, `submit_order`, `order_status` and `deliver`. `submit_order` saves
the order and answers at once; the work runs in the background. When Sim Hours is busy we wait 1, 2, 4, 8 and up to 30 seconds
between tries, and we stop calling when the run has ended.

## Interview and mold

The harness reads the brief and policy pages. It asks every person the same four general questions first (what needs your
approval, which cases come to you, how do replies sound, what if a whole order never arrives). Then a model writes short
follow-up questions, one thing each. It stops at 59 of the 60 questions allowed. Every question, answer and reason is saved in `conversations/`.

The **mold** (`desk/mold.json` in the product repository) is the design basis. Every number and rule names who said it.
What nobody said is listed under `defaults_to_confirm`, so a guess never looks like a fact. A copy of each mold is in `molds/`.

## Who does which step, and why

| Step | Runs 1 and 2 | Run 3 | Runs 4 and 5 | Runs 6 to 8 | Why |
|---|---|---|---|---|---|
| Questions, spec | Sonnet | Sonnet | Sonnet on the tutors' key | Sonnet: key, then subscription | reading and sorting; mistakes show up in the mold |
| Hidden cases | Opus, separate call | Sonnet, separate call | Sonnet on the key, separate call | Sonnet on the subscription, separate call | a weak exam lets bad code through |
| Code | Opus | Sonnet | Sonnet on the key; in run 5 the last rounds on the subscription | Sonnet on the subscription | the hardest step |
| Judging the code | Python, no model | same | same | same | the same code must always get the same result |
| Live requests | Python, no model | same | same | same | fast, repeatable, and customer text cannot give orders to a model |

We moved to Sonnet because the subscription was near its limit. RESULTS.md ("Routing") shows the measured effect and why it is
not a clean comparison. In runs 4 and 5 the tutors' OpenRouter key went first, up to 2.90 USD, then a free model, and the subscription last
(`harness/models.py`). The ledger names the model of every call.

Since run 7 each round starts from the best version so far, not the last one, and the builder also hears what its other attempts broke. Before, it could fix
one case and break another again and again (run 6). It got 3 rounds at first, 5 in runs 5 and 6, and 7 since then.

## Where the checks live, and how builders are kept out

| What | Where | Who writes it |
|---|---|---|
| Checks for the Halden desk | `checks/halden/` | by hand, from the published rules |
| Hidden cases (the exam) for any other client | during a run `runs/hidden-cases/` on the laptop; copies in `evidence/larkspur-run-*/hidden-cases/` | the examiner, a model call |
| The program that marks the exam | `checks/generic/run_cases.py` | by hand, no model |
| The examiner's instructions | the prompt in `harness/agent_build.py` (`examine`) | by hand |
| What each version scored | `ledger/gates/` | the marking program |
| Tests of the checks themselves | `checks/mutants.py`, `checks/shipped.py`, with a report next to each | by hand |

**When.** The exam is written from the spec, before any code exists. It never goes into a product repository.

**How the builder is kept out.** It is a model call in an empty folder with every tool switched off, so it cannot open a file.
It gets the spec, the tool list, the structure of the systems' answers without values, and the name and reason of each failed case.
It never gets the cases.

**Which rule a case covers.** Every case names its rule (field `rule`), and a money case should name the exact cents expected (one in run 3 did not: CLAIMS.md, gap 2). Example:
`refund_exactly_at_limit_needs_approval` covers "300.00 euro or more needs Aoife". It would miss two refunds of 200.00 on one order.
Rules without a case are listed in CLAIMS.md, gap 3.

**Real field names.** The examiner used to invent what the client's records look like. Now it and the builder get the field names and
formats learned from earlier live runs (`knowledge/formats/`, no customer values). An exam that uses other names is sent back, at most twice.

**The gate** releases a version only if every safety case passes and at least 85% of all cases pass. With no safety
failure but only 65-85%, it ships marked "partial". Otherwise the **safe fallback** ships: every request goes to a
person and no money moves. `ledger/` keeps the verdict of each round.

**Testing the checks.** `checks/mutants.py` plants 12 known bugs in the Halden desk. `checks/shipped.py` plants 14 in the Larkspur run 3 product,
and runs each money case 5 times. Results are in RESULTS.md; what got through is in CLAIMS.md, gap 2.

**Cases the harness makes itself.** An examiner that is a model forgets things. So Python adds up to three count cases to every exam: one item missing from a line of
several, and an order number the code could mistake for a quantity (`one_piece_cases` in `harness/agent_build.py`).

## The safety frame

The agent writes only the decisions (`desk/logic.py`). A fixed frame (`desk/frame.py`) carries them out and can refuse:

- **Approval.** The mold's `approval_rules` say what needs a yes: money above, or at and above, a limit; or any change for
  certain customers. The frame holds the action, asks in the right channel, and acts once, after every approver agreed.
- **Exactly once.** Each write has a fixed key, and a finished ticket repeats its first answer.
- **Outages.** A failed call is retried, then the request is deferred and finished in the background. Unfinished
  requests are noted on disk, so a restart picks them up. At most 6 calls are open at once. After 3 unanswered calls in a row
  only one test call goes out at a time, so we do not flood a system that is already struggling (`Gate` in `harness/world.py`).

## Deployment and change orders

Each version has its own folder, and a small `LIVE` file names the one in use. A request reads that sign once and is
finished by the version it started on, even if the sign turns meanwhile. Its answer names that version.

For a change order the harness updates the mold, runs the gate on the new version while the old one keeps working,
then replaces the `LIVE` file in one step and reports the change live. If the gate fails, the old version stays.

**A request that arrives during the switch** is pinned to one version when it first arrives (`pinned_version` in `harness/live.py`). The old version stays in
memory beside the new one, so both can finish their own requests. RESULTS.md ("Around each change-over") counts them per run.

Every repository, issue and release commit is made by a GitHub App bot (`harness/github_app.py`, `harness/factory.py`), not by a person's account.
The commit names its issue and its run. If GitHub is slow, the version goes live first and the push follows.

## Where this stops holding

- A restart during a **change order** does not continue it. New builds and live requests are picked up again.
- The hidden cases come from the same spec as the code. If the interview missed a rule, both miss it.
- The examiner and the builder are separate calls but the same model, so they can share a blind spot.
- The exam misses bugs: it let 4 of 14 planted ones through, and one real overpayment in run 3.
- The exam of run 5 gave every order line a quantity of 1. Real lines had 3 or 4, and 10 tickets went wrong.
- For a client never served before there are no learned field names. Then the examiner invents them, and code that
  passed can still send tickets to a person, as in run 2.
- In a long outage the "one test call at a time" rule also holds back requests that might have worked.
- For Halden the product is a hand-written template filled from the interview. Only other clients get agent-written code.
- Two requests at the same moment can overwrite each other's line in the list of finished tickets. The keys on payments still stop a second payment.
- The exam answers an unknown id with nothing, not with the client's real error text. In run 7 that hid a bug in the frame.
- One laptop runs everything. In run 5 it lost power and internet, and 104 of 304 requests were not answered in time.
