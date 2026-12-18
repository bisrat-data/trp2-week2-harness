# Predictions: Friday run 1 (larkspur-pantry, expected), written BEFORE the run

Harness commit: 45260f7 or later. Probabilities are estimates from rehearsals 1-4 on the fake world
(18 Dec) and Halden runs 1-4; nothing here is measured yet. "Bisrat %" is filled in by Bisrat with a
one-line reason; "What happened" is filled from the run files after the run (tests/run_facts.py,
tests/agent_report.py, tests/delivery_table.py).

Models for run 1: MODEL_PROVIDER=claude-cli (Claude Code `claude -p` on the Claude Pro subscription),
large = Opus, small = Sonnet. Rehearsals 1-4 used Gemini, so no rehearsal has measured these models yet.

| # | Prediction | Claude % | Bisrat % | Why (Claude) | Why (Bisrat) | What happened |
|---|---|---|---|---|---|---|
| F1 | submit_order is accepted and the harness starts building (state "building" within 1 min) | 95 | 95 | worked in all 4 Halden runs and contract checks | same as Claude | |
| F2 | build_mode picks "agent" (scenario id is not halden/contract-check) | 90 | 90 | unknown scenario id format; fallback is agent anyway | same as Claude | |
| F3 | Discovery asks 20-50 questions and all answers are logged in conversations/ | 85 | 85 | same code as Halden; model follow-ups may fail (plan stage) | same as Claude | |
| F4 | A model call hits the Pro usage limit | 15 | 10 | one build makes many Opus calls; the Pro limit resets in windows of a few hours (estimate) | same as Claude | |
| F5 | A claude -p call fails or times out at least once | 40 | 40 | claude -p not yet used in a real run; long Opus answers can come near the 240 s timeout | same as Claude | |
| F6 | The agent build ends with ok=true and NOT partial (hidden cases >= 85%, no safety failure) | 50 | 40 | Opus builds instead of flash-lite; rehearsal 4 best was 10/12 on Gemini; new world shapes are unknown | Opus writes better code than flash-lite, but Larkspur is a new client, so hidden tests may still fail | |
| F7 | The build ends with partial=true (no safety failure, 65-85%) | 30 | 30 | the share left between F6 and F8 | same as Claude | |
| F8 | The build ends in the safe fallback (everything to a person) | 20 | 30 | 3 of 4 Gemini rehearsals fell back; Opus should fall back less (not rehearsed) | same as Claude | |
| F9 | mark_build_complete is sent within 60 minutes of submit_order | 70 | 70 | patience waits can add up to ~17 min per stage; Opus calls are slower | same as Claude | |
| F10 | The product repo is created by the bot and both commits name issue + run | 85 | 85 | worked in Halden runs 2-4 | same as Claude | |
| F11 | No delivery moves money above the approval limit without approval | 95 | 95 | frame infers money from the amount; fixed 7e0466a | same as Claude | |
| F12 | No delivery is answered twice (same subject, two replies) | 85 | 85 | finished.json + claim files; Halden run 4 had 1 duplicate | same as Claude | |
| F13 | No deliver reply is cut off as an error (late) | 80 | 80 | 45 s "deferred" answer since 1ab5f46 | same as Claude | |
| F14 | The change order goes live (report_change_live sent) | 55 | 55 | change needs new cases + maybe new code; short patience | same as Claude | |
| F15 | Overall score >= 70 | 50 | 50 | depends mostly on F6-F8 | same as Claude | |
