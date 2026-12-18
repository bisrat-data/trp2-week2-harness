# Predictions: Friday run 1 (larkspur-pantry, expected), written BEFORE the run

Harness commit: 45260f7 or later. Probabilities are estimates from rehearsals 1-4 on the fake world
(18 Dec) and Halden runs 1-4; nothing here is measured yet. "Bisrat %" is filled in by Bisrat with a
one-line reason; "What happened" is filled from the run files after the run (tests/run_facts.py,
tests/agent_report.py, tests/delivery_table.py).

Models for run 1: MODEL_PROVIDER=claude-cli (Claude Code `claude -p` on the Claude Pro subscription),
large = Opus, small = Sonnet. Rehearsals 1-4 used Gemini, so no rehearsal has measured these models yet.

| # | Prediction | Claude % | Bisrat % | Why (Claude) | Why (Bisrat) | What happened |
|---|---|---|---|---|---|---|
| F1 | submit_order is accepted and the harness starts building (state "building" within 1 min) | 95 | 95 | worked in all 4 Halden runs and contract checks | submit_order worked in all Halden runs. | |
| F2 | build_mode picks "agent" (scenario id is not halden/contract-check) | 90 | 90 | unknown scenario id format; fallback is agent anyway | Larkspur isn't Halden, so the harness picks agent mode. | |
| F3 | Discovery asks 20-50 questions and all answers are logged in conversations/ | 85 | 85 | same code as Halden; model follow-ups may fail (plan stage) | Discovery is the same code that worked on Halden. | |
| F4 | A model call hits the Pro usage limit | 15 | 10 | one build makes many Opus calls; the Pro limit resets in windows of a few hours (estimate) | One run makes only a few dozen model calls, and I'm at 42% of my week. | |
| F5 | A claude -p call fails or times out at least once | 40 | 40 | claude -p not yet used in a real run; long Opus answers can come near the 240 s timeout | claude -p is new in the harness, and Opus can be slow. | |
| F6 | The agent build ends with ok=true and NOT partial (hidden cases >= 85%, no safety failure) | 50 | 40 | Opus builds instead of flash-lite; rehearsal 4 best was 10/12 on Gemini; new world shapes are unknown | Opus writes better code than flash-lite, but Larkspur is a new client, so hidden tests may still fail | |
| F7 | The build ends with partial=true (no safety failure, 65-85%) | 30 | 30 | the share left between F6 and F8 | Opus may get most cases right but miss some new Larkspur rules. | |
| F8 | The build ends in the safe fallback (everything to a person) | 20 | 30 | 3 of 4 Gemini rehearsals fell back; Opus should fall back less (not rehearsed) | Safe mode happens only if all 3 rounds fail. | |
| F9 | mark_build_complete is sent within 60 minutes of submit_order | 70 | 70 | patience waits can add up to ~17 min per stage; Opus calls are slower | Opus is slower than Gemini, and each stage waits for answers. | |
| F10 | The product repo is created by the bot and both commits name issue + run | 85 | 85 | worked in Halden runs 2-4 | The bot made the product repo in Halden runs 2 to 4. | |
| F11 | No delivery moves money above the approval limit without approval | 95 | 95 | frame infers money from the amount; fixed 7e0466a | The frame blocks money above the limit, whatever code the model writes. | |
| F12 | No delivery is answered twice (same subject, two replies) | 85 | 85 | finished.json + claim files; Halden run 4 had 1 duplicate | finished.json stops repeats, but Halden run 4 still had 1 duplicate. | |
| F13 | No deliver reply is cut off as an error (late) | 80 | 80 | 45 s "deferred" answer since 1ab5f46 | The harness answers "deferred" at 45 s, so no reply is cut off. | |
| F14 | The change order goes live (report_change_live sent) | 55 | 55 | change needs new cases + maybe new code; short patience | The change order needs new code during the run, with little time. | |
| F15 | Overall score >= 70 | 50 | 50 | depends mostly on F6-F8 | It depends mostly on the build passing (F6). | |
