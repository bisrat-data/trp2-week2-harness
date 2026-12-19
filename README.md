# Delivery harness (TRP2 Week 2)

This harness works like a small contractor firm made of software. A client sends an order ("build us a
desk that answers these tickets"). The harness interviews the client's people, writes the rules down, has
coding agents build the app, tests it with cases the builder never sees, releases it, and then runs it on live
requests. When the client changes a rule mid-shift, it ships a new version without stopping the old one.

- How it works and why: [DESIGN.md](DESIGN.md)
- What it released: [RELEASES.md](RELEASES.md)
- Time, cost and results: [RESULTS.md](RESULTS.md)
- What we claim, every known gap, and advice for the client: [CLAIMS.md](CLAIMS.md)

## Start it

Needs Linux or WSL, Python 3.14 (the version we run), git, and the Claude Code CLI signed in to a subscription.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Put the settings in a file outside this repository, for example `~/.trp2-secrets.env`:

| Setting | What it is |
|---|---|
| `SIMHOURS_RELAY_KEY` | the key of our relay endpoint in Sim Hours |
| `GITHUB_APP_ID`, `GITHUB_APP_KEY_PATH`, `GITHUB_APP_ORG` | the bot that makes the product repositories |
| `MODEL_PROVIDER=claude-cli`, `MODEL_LARGE=sonnet`, `MODEL_SMALL=sonnet` | which models do the work (runs 1 and 2 used `opus` as the large one) |
| `TUTOR_API_KEY` (optional) | an OpenRouter key, used when Claude reaches its usage limit, or first with `scripts/start_relay.sh tutor` (runs 4 and 5) or `saver` (runs 6 to 8) |
| `CLAUDE_BIN` | path of the `claude` program, if it is not on the PATH |

Then start the relay and leave it running for the whole run:

```bash
source ~/.trp2-secrets.env && python -m harness.relay
```

Expect the line `connected to relay ...`, and an `ALIVE` line every 5 minutes. Then start the scenario in Sim Hours.

## Try it without Sim Hours

```bash
python -m pytest -q checks tests        # all checks and tests
python checks/mutants.py                # plant 12 known bugs in the Halden desk: do the checks catch them?
python checks/shipped.py                # plant 14 in the Larkspur desk, and repeat its money checks 5 times
python scripts/make_records.py --check  # do the ledger, the deliveries and the releases agree?
python tests/fake_world.py              # window 1: a pretend client world
HARNESS_LOCAL_TEST_WORLD=1 SIMHOURS_WORKDIR=/tmp/e2e python tests/e2e_agent_fake.py    # window 2: order to live change
```

The last command uses scripted model answers, so it costs nothing. `tests/rehearse_build.py` repeats a real
build with the real models, from the saved interview of an earlier run.

## Coding harness and models

| Work | Coding harness | Runs 1 and 2 | Run 3 | Runs 4 and 5 | Runs 6 to 8 |
|---|---|---|---|---|---|
| Follow-up questions, writing the spec | Claude Code CLI, `claude -p` | Sonnet | Sonnet | Sonnet by API | Sonnet by API, then Claude Code CLI |
| Writing the hidden cases | Claude Code CLI, a separate call | Opus | Sonnet | Sonnet by API | Sonnet |
| Writing the product's code | Claude Code CLI | Opus | Sonnet | Sonnet by API; run 5's last two rounds Claude Code CLI | Sonnet |
| Running the cases, releasing, answering live requests | none: plain Python | none | none | none | none |

If a model fails, the other one is tried, and the ledger records it. `harness/models.py` can also use any
OpenAI-style service; our rehearsals on 17 and 18 Dec used Google's Gemini models that way.

## Where things are

| Path | What is in it |
|---|---|
| `harness/relay.py`, `front_door.py` | collecting orders and requests from Sim Hours; the four tools it calls |
| `harness/pipeline.py`, `agent_build.py`, `factory.py` | from order to release, and change orders |
| `harness/live.py`, `store.py`, `world.py` | versions and live requests; memory on disk; calls to the client's systems |
| `product_template/desk/` | the fixed safety frame around every agent-built product |
| `product_template/refund_desk/` | the Halden Trail refund desk |
| `checks/` | the checks builders never see |
| `conversations/` | every question to the client's people, with the answer and why we asked |
| `molds/` | the rules of each product, with who said them and what is only assumed |
| `ledger/` | every step of every run: time, model, tokens, cost, gate results |
| `deliveries/` | every request: when, which version served it, what happened |
| `knowledge/formats/` | field names and formats learned from earlier runs (no customer values) |
| `evidence/` | the raw files of each run: letters, calls, ledger, check results |

The products are separate public repositories, made by the bot: <https://github.com/bisrat-trp2-products>.

## Whose work is what

- **Libraries used as they are:** the MCP Python SDK, uvicorn, PyJWT, pytest and standardwebhooks (tests only).
- **Written for this project, with Claude as the coding assistant:** everything in `harness/`, `checks/`, `tests/` and
  `product_template/`. Commits made with Claude Code name it as co-author.
- **Written by the harness during a run:** `desk/logic.py` and `desk/mold.json` in agent-built product repositories.
- **Written by hand, not by the harness:** the Halden refund desk template. Its rules were published in the brief.
- **Bisrat's own part:** the decisions. Rules must come from the client through the harness's own questions, never typed in by hand.
  Run 2 was stopped, fixed and continued. The models and the budget for each run. The percentages and reasons in
  `docs/PREDICTIONS-larkspur-run2.md`, written before that run.
