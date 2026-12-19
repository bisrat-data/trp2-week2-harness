# Design

> DRAFT, 19 Dec, before Larkspur run 2. Times, costs and scores belong in RESULTS.md, with the file each comes from.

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

The harness reads the brief and policy pages, then asks the people short questions, one thing each, at most 50 of the 60 allowed. Every question,
answer and reason is saved in `conversations/`.

The **mold** (`desk/mold.json` in the product repository) is the design basis. Every number and rule names who said it.
What nobody said is listed under `defaults_to_confirm`, so a guess never looks like a fact.

## Who does which step, and why

| Step | Done by | Why |
|---|---|---|
| Questions, spec | Sonnet | reading and sorting; mistakes show up in the mold |
| Hidden cases | Opus, separate call | a weak exam lets bad code through |
| Code | Opus | the hardest step |
| Judging the code | Python, no model | the same code must always get the same result |
| Live requests | Python, no model | fast, repeatable, and customer text cannot give orders to a model |

The builder gets at most 3 rounds and improves its last version each time.

## Where the checks live, and how builders are kept out

- `checks/halden/`: checks for the Halden desk, written by hand from its published rules.
- `checks/generic/run_cases.py`: runs the hidden cases of any other client.
- The hidden cases are written during the run, from the spec, before any code exists. They are stored in the harness's
  work folder `runs/hidden-cases/`, never in a product repository.

The builder is a model call in an empty folder with every tool switched off, so it cannot open a file. It gets
the spec, the tool list, the structure of the systems' answers without values, and the name and reason of each
failed case. It never gets the cases.

**The gate** releases a version only if every safety case passes and at least 85% of all cases pass. With no safety
failure but only 65-85%, it ships marked "partial". Otherwise the **safe fallback** ships: every request goes to a
person and no money moves. To test the checks themselves, `checks/mutants.py` plants 12 known bugs in the
Halden desk; the result is in `checks/mutation-report.json`.

## The safety frame

The agent writes only the decisions (`desk/logic.py`). A fixed frame (`desk/frame.py`) carries them out and can refuse:

- **Approval.** The mold's `approval_rules` say what needs a yes: money above, or at and above, a limit; or any change for
  certain customers. The frame holds the action, asks in the right channel, and acts once, after every approver agreed.
- **Exactly once.** Each write has a fixed key, and a finished ticket repeats its first answer.
- **Outages.** A failed call is retried, then the request is deferred and finished in the background. Unfinished
  requests are noted on disk, so a restart picks them up.

## Deployment and change orders

Each version has its own folder, and a small `LIVE` file names the one in use. A request reads that sign once and is
finished by the version it started on, even if the sign turns meanwhile. Its answer names that version.

For a change order the harness updates the mold, runs the gate on the new version while the old one keeps working,
then replaces the `LIVE` file in one step and reports the change live. If the gate fails, the old version stays.

Every release commit is made by the bot and names its issue and its run.

## Where this stops holding

- A restart during a **change order** does not continue it. New builds and live requests are picked up again.
- The hidden cases come from the same spec as the code. If the interview missed a rule, both miss it.
- The inspector and the builder are separate calls but the same model, so they can share a blind spot.
- The inspector invents what the client's systems answer. If the real answers look different, code that passed can
  still send tickets to a person.
- For Halden the product is a hand-written template filled from the interview. Only other clients get agent-written code.
- One laptop runs everything. If it sleeps or loses its connection, live requests wait.
