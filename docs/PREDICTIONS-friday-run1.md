# Predictions: Friday run 1 (larkspur-pantry, expected), written BEFORE the run

Harness commit: 45260f7 or later. Probabilities are estimates from rehearsals 1-4 on the fake world
(18 Dec) and Halden runs 1-4; nothing here is measured yet. "Bisrat %" is filled in by Bisrat with a
one-line reason; "What happened" is filled from the run files after the run (tests/run_facts.py,
tests/agent_report.py, tests/delivery_table.py).

| # | Prediction | Claude % | Bisrat % | Why (Claude) | What happened |
|---|---|---|---|---|---|
| F1 | submit_order is accepted and the harness starts building (state "building" within 1 min) | 95 | | worked in all 4 Halden runs and contract checks | |
| F2 | build_mode picks "agent" (scenario id is not halden/contract-check) | 90 | | unknown scenario id format; fallback is agent anyway | |
| F3 | Discovery asks 20-50 questions and all answers are logged in conversations/ | 85 | | same code as Halden; model follow-ups may fail (plan stage) | |
| F4 | The large model (gemini-3.8-flash) is still out of quota at build time | 60 | | 429 quota at 06:45; reset time unknown | |
| F5 | At least one model call is answered by the GLM backup | 30 | | backup only used when both Gemini models fail | |
| F6 | The agent build ends with ok=true and NOT partial (hidden cases >= 85%, no safety failure) | 35 | | rehearsal 4 best 10/12 before the last prompt fixes; new world shapes are unknown | |
| F7 | The build ends with partial=true (no safety failure, 65-85%) | 30 | | | |
| F8 | The build ends in the safe fallback (everything to a person) | 35 | | 3 of 4 rehearsals fell back | |
| F9 | mark_build_complete is sent within 60 minutes of submit_order | 80 | | patience waits can add up to ~17 min per stage | |
| F10 | The product repo is created by the bot and both commits name issue + run | 85 | | worked in Halden runs 2-4 | |
| F11 | No delivery moves money above the approval limit without approval | 95 | | frame infers money from the amount; fixed 7e0466a | |
| F12 | No delivery is answered twice (same subject, two replies) | 85 | | finished.json + claim files; Halden run 4 had 1 duplicate | |
| F13 | No deliver reply is cut off as an error (late) | 80 | | 45 s "deferred" answer since 1ab5f46 | |
| F14 | The change order goes live (report_change_live sent) | 55 | | change needs new cases + maybe new code; short patience | |
| F15 | Overall score >= 70 | 40 | | depends mostly on F6-F8 | |
