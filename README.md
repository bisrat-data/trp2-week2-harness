# Delivery harness (TRP2 Week 2)

This harness works like a small contractor firm made of software. A client sends an order ("build us a
desk that answers these tickets"). The harness interviews the client's people, writes the rules down, has
coding agents build the app, tests it with cases the builder never sees, releases it, and then runs it on live
requests. When the client changes a rule mid-shift, it ships a new version without stopping the old one.

- How it works and why: [DESIGN.md](DESIGN.md)
- Builds and releases: RELEASES.md. Cost, time and results: RESULTS.md. Claims and known gaps: CLAIMS.md.

> DRAFT, 19 Dec: RELEASES.md, RESULTS.md, CLAIMS.md, `ledger/` and `deliveries/` are added after the Larkspur run.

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
| `MODEL_PROVIDER=claude-cli`, `MODEL_LARGE=opus`, `MODEL_SMALL=sonnet` | which models do the work |
| `CLAUDE_BIN` | path of the `claude` program, if it is not on the PATH |

Then start the relay and leave it running for the whole run:

```bash
source ~/.trp2-secrets.env && python -m harness.relay
```

Expect the line `connected to relay ...`, and an `ALIVE` line every 5 minutes. Then start the scenario in Sim Hours.

## Try it without Sim Hours

```bash
python -m pytest -q checks tests        # all checks and tests
python checks/mutants.py                # plant 12 known bugs and see which ones the checks catch
python tests/fake_world.py              # window 1: a pretend client world
HARNESS_LOCAL_TEST_WORLD=1 SIMHOURS_WORKDIR=/tmp/e2e python tests/e2e_agent_fake.py    # window 2: order to live change
```

The last command uses scripted model answers, so it costs nothing. `tests/rehearse_build.py` repeats a real
build with the real models, from the saved interview of an earlier run.

## Coding harness and models

| Work | Coding harness | Model |
|---|---|---|
| Follow-up questions, writing the spec | Claude Code CLI, `claude -p` | Sonnet |
| Writing the hidden cases | Claude Code CLI, a separate call | Opus |
| Writing the product's code | Claude Code CLI | Opus |
| Running the cases, releasing, answering live requests | none: plain Python | none |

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
| `conversations/` | every question to the client's people, with the answer |
| `evidence/` | the raw files of each run: letters, calls, ledger, check results |

The products are separate public repositories, made by the bot: <https://github.com/bisrat-trp2-products>.

## Whose work is what

- **Libraries used as they are:** the MCP Python SDK, uvicorn, PyJWT, pytest and standardwebhooks (tests only).
- **Written for this project, with Claude as the coding assistant:** everything in `harness/`, `checks/`, `tests/` and
  `product_template/`. Commits made with Claude Code name it as co-author.
- **Written by the harness during a run:** `desk/logic.py` and `desk/mold.json` in agent-built product repositories.
- **Written by hand, not by the harness:** the Halden refund desk template. Its rules were published in the brief.
- **Bisrat's own part:** TODO (Bisrat): name the decisions and parts that are yours.
