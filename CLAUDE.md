# CLAUDE.md: handover for Claude Code (VS Code, WSL)

This repo is Bisrat's TRP2 Week 2 delivery harness (10 Academy). Until 18 Dec it was built with Claude in a
claude.ai project. That chat is NOT visible from here; this file is the handover. Read it fully first.

## Who you work with and how
- Bisrat: civil engineer, new to programming, time zone EAT (UTC+3). Goal: score 90+ AND understand
  everything well enough to explain it live in the Parrot interview.
- Simple English. Everyday or construction analogies first (abstract words like "localhost" confuse).
- One step at a time: say what to run, why, and what output to expect. Give commands ONE at a time.
- After each piece, ask ONE short check question and correct the answer honestly.
- Never invent numbers or results. Label estimates. Every number in a doc must come from a script that
  reads real run files (tests/run_facts.py, tests/delivery_table.py, tests/agent_report.py).
- Bisrat decides when to rest. Don't suggest stopping.
- Predictions with probabilities are written and committed BEFORE each graded run (docs/PREDICTIONS-*.md);
  Bisrat writes their own % with a reason, not a copy of Claude's.

## Security (strict)
- NEVER read, print or cat `~/.trp2-secrets.env`, `~/.trp2-keys/` or any key. Never ask for a key.
  Keys are typed by Bisrat with `read -rsp` (a hidden prompt, alone, never inside a multi-line block).
- Before every commit run a key check, e.g.
  `git diff --cached | grep -nEi 'AIza[0-9A-Za-z_-]{30,}|sk-or-|sk-[A-Za-z0-9]{20,}|whsec_[A-Za-z0-9+/=]{20,}|BEGIN [A-Z ]*PRIVATE KEY|ghp_|github_pat_'`
  (no output = OK). This repo is PUBLIC.
- Remind Bisrat to run `clear` before screenshots of a terminal.
- A Claude subscription is not an API key: the harness's models come from MODEL_* settings (below).

## What the harness is (one paragraph)
Sim Hours plays a client. It sends `submit_order` to our front door (MCP tools describe, submit_order,
order_status, deliver). The harness interviews the client's people (view / ask_person), writes a mold
(rules + numbers with sources), builds the product with coding agents, checks it with hidden cases the
builder never sees, commits it to a product repo with a GitHub App bot, deploys it, serves live deliveries
(exactly once, approvals, outages), and applies a change order blue-green (report_change_live).
Transport: RELAY (our laptop polls Sim Hours; HTTPS/ngrok never worked).

## Key files
- harness/relay.py: the post office loop (endpoint_inbox_next/ack/reply), webhooks, approvals sweeper.
  Start: `source ~/.trp2-secrets.env && python -m harness.relay`
- harness/front_door.py: the four MCP tools; `deliver` answers "deferred" at 45 s and finishes in the
  background (Halden run 4 had 3 late replies from slow world calls).
- harness/pipeline.py: order -> discovery -> build (template for Halden, AGENT for any other client,
  `build_mode`) -> repo/commit -> deploy -> mark_build_complete; `apply_change` for change orders.
- harness/agent_build.py: analyse (spec) -> examine (inspector writes hidden cases, never sees code) ->
  implement (builder writes desk/logic.py; sees read-answer SHAPES and failure reasons, never the cases)
  -> evaluate (checks/generic/run_cases.py runs every case through the real frame). 3 rounds. Ships
  "partial" if best round has no safety failure and >= 65%; else safe fallback (everything to a person).
- product_template/desk/frame.py: hand-written safety frame (tool guard, money inferred from amount args,
  approval above policy approval_limit_cents, "when": "waiting" actions, idempotency keys, finished.json).
- harness/models.py: model gateway. Routes small/large(+backup). Defaults gemini-3.5-flash-lite (small)
  and gemini-3.8-flash (large). BACKUP_* = OpenRouter `z-ai/glm-5.3:free`. Busy retry 10/30 s; timeout ->
  model goes last 30 min; 429 "quota" -> skipped 6 h; build stages wait up to ~17 min if all are busy.
  `python -m harness.models` (smoke), `--list`, `--list backup`.
- product_template/refund_desk/: the Halden refund desk (R1-R12) used in the interim.
- evidence/halden-run-1..4/: real run files. docs/RUN4-DELIVERIES*.md: run 4 delivery table.
- docs/INTERVIEW-SCRIPTS-halden.md: first-person scripts tracing one delivery (TK-115) call by call.

## Commands
- All tests: `python -m pytest -q checks tests` (83 passed at commit 45260f7).
- Rehearsal with the real model on the fake world (two windows):
  1. `python tests/fake_world.py`
  2. `rm -rf /tmp/e2e-real && source ~/.trp2-secrets.env && env -u GITHUB_APP_ID E2E_REAL_MODEL=1 HARNESS_LOCAL_TEST_WORLD=1 SIMHOURS_WORKDIR=/tmp/e2e-real python tests/e2e_agent_fake.py`
  3. `python tests/agent_report.py /tmp/e2e-real test`
- Self-test the Halden desk: `python tests/try_ticket.py --orders`, then `python tests/try_ticket.py HO-101 "..."`.
- Run facts / tables: `python tests/run_facts.py <evidence dir> <run id>`,
  `python tests/delivery_table.py <evidence dir> <relay log> <run id> [phone]`.

## Official facts (from tutors / Slack, as of 18 Dec 12:00 EAT)
- Final 1 = Larkspur Pantry scenario, started from Sim Hours My agents -> Endpoints (relay endpoint).
  5 harness runs. Deadline Sat 19 Dec 23:00 EAT. Mark the chosen run "Submit as final" (only once).
  Runs end by themselves: do NOT press End run.
- No sandbox this week (Final 2 container not needed; Dockerfile + harness/sandbox.py are kept, unused).
- Final 3: repos + README, DESIGN, RELEASES, RESULTS, CLAIMS, ledger/, conversations/, deliveries/.
- Tutors give each student a $3-limit API key today; how it reaches the harness (model_gateway field in
  submit_order? our own settings?) is NOT known yet. Do not change model settings until Bisrat brings
  the answer. The harness logs every order payload with secrets hidden, so the first run will show it.
- Product repos must be made by the bot (GitHub App) during a run; repo and harness are public; each
  product commit names its issue and run.
- Interim result: 93.93/100 after regrade. Parrot interview lesson: trace ONE specific delivery end to end
  with the real tool calls in order and real times; general answers scored 1/5. Bisrat wants word-for-word
  first-person scripts built from run files.

## State on 18 Dec ~13:00 EAT
- Rehearsals 1-4 (fake world, real models) each found contract problems, all fixed (commits 7e0466a,
  891c19f, 393ef2c, 30b7ac9, 45260f7). Best so far: 10/12 hidden cases (rehearsal 4, before last fixes).
  Rehearsal 5 result: not yet seen.
- gemini-3.8-flash answers 429 "exceeded your current quota" (free daily quota) since 06:45 EAT;
  gemini-3.5-flash-lite works; GLM backup configured but not yet used in a run.
- docs/PREDICTIONS-friday-run1.md: Claude's % written; Bisrat's % column still empty. Commit before run 1.
- Plan: rehearsal 5 report -> Bisrat's predictions committed -> start relay -> Check health -> Larkspur
  run 1 early (to learn the real world shapes, as Halden run 1 did) -> evidence to evidence/larkspur-run-1/
  -> fix -> later runs -> Submit as final -> Final 3 docs -> interview scripts from run files.

## Laptop and setup (read before giving commands)
- HP Pavilion i5-6200U, 2 cores, 8 GB RAM, spinning HDD (slow disk). WSL2 Ubuntu has 6 GB RAM + 4 GB swap.
  Run ONE heavy job at a time (no parallel test runs while the relay serves a graded run).
- Use WSL Ubuntu, NOT PowerShell: the venv, scripts and paths are Linux. Open VS Code from an Ubuntu window:
  `cd ~/trp2-week2-harness && code .` and check that the bottom-left corner says "WSL: Ubuntu".
  If it does not, install the "WSL" extension in VS Code and run `code .` again from Ubuntu.
- Repo: `~/trp2-week2-harness` (keep code inside WSL `~/`, never under /mnt/c: much slower).
  Python venv: `source .venv/bin/activate` (Python 3.14, mcp 2.3.0).
- Windows Bisrat keeps open (VS Code WSL terminals are fine):
  1. relay window: `source ~/.trp2-secrets.env && python -m harness.relay` (leave running during a run)
  2. spare window: git pull, tests, reports
  3. fake_world window: only for rehearsals (`python tests/fake_world.py`)
- Secrets: `~/.trp2-secrets.env` (Sim Hours signing secret + relay key, model keys, GitHub App settings)
  and `~/.trp2-keys/` (GitHub App private key). NEVER read, cat, print or open either. Load them only with
  `source`. New keys are typed by Bisrat with `read -rsp` alone on one line.
- GitHub: `gh` is logged in as bisrat-data. Product repos are created by the GitHub App bot in a separate
  free products org (the App cannot create repos in a personal account).
- Git: copy-paste from chat once added U+00A0 spaces and CRLF; `.gitattributes` forces LF. Prefer files in
  the repo over pasted code.

## Background notes in this repo
- `docs/context/01-summary.md`: the Week 2 task, deliverables, deadlines (EAT), Slack clarifications.
- `docs/context/02-rubric.md`: the official 17-row rubric (1/3/5, no weights) and our reading of it.
- `docs/context/03-checklist.md`: rubric row -> file -> evidence -> likely interview question.
- `docs/context/halden-lessons.md`: what each Halden run taught us, and the interview lesson.
- `docs/context/interview/`: TK-115 script and the run 4 delivery tables (from tests/delivery_table.py).
- These are working notes from the claude.ai project; verify numbers against run files before quoting.

## Course originals: keep OUTSIDE the repo (repo is public)
Bisrat keeps these in `~/trp2-context/` on the laptop. Read them there when needed; never commit them:
- Week 2 brief, Interim page and Final page (the 3 .docx from the "Technical Challenge" zip)
- "Factory contract v1 & schema guide" (Sim Hours Practice > Help), as PDF or text
- Halden world pages and the Larkspur Pantry preview pages from Sim Hours
- Sim Hours run debrief PDFs / screenshots of run pages, and the week schedule .xlsx
- Delivery Challenge files are a separate task (separate project); not needed here.
