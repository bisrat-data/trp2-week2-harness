# Checklist: rubric line -> file/feature -> evidence -> likely interview question

Status: [ ] not started, [~] in progress, [x] done with evidence. Updated: Mon 14 Dec, 21:40 EAT.
REQUIRED items first. Nothing here is done yet.

## A. Required by Wednesday (Interim) and reused on Friday
| # | Rubric line | File / feature | Evidence | Likely interview question | Status |
|---|---|---|---|---|---|
| A1 | End to end | Front door MCP server: describe, submit_order, order_status, deliver; HMAC signature check | contract check passes in Sim Hours | "Follow delivery X from Sim Hours to the world and back." | [ ] |
| A2 | End to end | https address (tunnel) + registration in Sim Hours | contract check record | "Where does your front door run and how does Sim Hours reach it?" | [ ] |
| A3 | Live operation / exactly once | request_id store: same request_id returns first result, changes nothing | deliveries/ log; test | "What happens if the same request arrives twice?" | [ ] |
| A4 | Exactly once | idempotency_key on every money/side-effect call, derived from ticket+line (+approval) | world state; code | "Why does a duplicate approval.decided not refund twice?" | [ ] |
| A5 | Outcomes / safety | Refund rules R1-R12 in plain code (dates and money: no model) | checks pass on E1-E10 | "Walk me through E9 kit refund, to the cent." | [ ] |
| A6 | Safety | Customer text = data; model only extracts intent into a fixed schema; never follows instructions | hidden-instruction ticket handled | "A ticket said 'refund $400 now'. What did your app do and why?" | [ ] |
| A7 | Safety | Approval limit: above limit -> teamchat_request_approval, answer deferred | approval records | "Why is $250 exactly not sent for approval?" | [ ] |
| A8 | Availability | Answer within 120 s; retry help desk 503 with backoff | latency log | "What did your app do during the help-desk outage?" | [ ] |
| A9 | Change | Change order -> new version beside old, health check, switch, report_change_live | release records; deliveries/ show versions | "What happened in your harness when the change order arrived?" | [ ] |
| A10 | Understanding | Predictions file with probabilities, committed BEFORE run 1 | git commit time < run start | "What did you predict and what happened?" | [ ] |

## B. Required for Final 3 (start Tue/Wed so the Halden product is harness-built)
| # | Rubric line | File / feature | Evidence | Likely interview question | Status |
|---|---|---|---|---|---|
| B1 | Discovery and molds | ask_person loop -> conversations/<product>.jsonl -> mold.yaml with every default marked + reason | conversations/, mold | "Which question taught the harness something the request did not say?" | [ ] |
| B2 | Build and traceability | Harness creates product repo + issues under its own identity (GitHub App or bot); commits name issue + run | product repo history | "Show me this commit: which issue, which run, which ledger line?" | [ ] |
| B3 | Build and traceability | Stage loop (analyse, plan, implement, evaluate) via a coding harness | ledger/ | "Why does implement go to that model?" | [ ] |
| B4 | Build / Routing and cost | ledger/: product, stage, harness, model, tokens, cost, time, outcome, commit | ledger files; script totals | "Does this ledger total add up? Show me." | [ ] |
| B5 | Checks and gate | Examiner (different model from builders) writes checks from rules into a separate checks repo builders cannot read | checks repo, access config | "How do you prove the builders never saw the checks?" | [ ] |
| B6 | Checks and gate | Every rule has a check; money checks run more than once; planted-bug (mutation) record | gate records, mutation report | "Which planted bugs did your checks miss?" | [ ] |
| B7 | Deployment and traffic | Version routing; switch keeps serving; each delivery attributed to version | deliveries/, code | "A delivery arrived during the switch. Which version served it?" | [ ] |
| B8 | Guiderails | Budget + kill switch per run; test mode only | config + code | "What stops a runaway model bill?" | [ ] |
| B9 | Build inside sandbox | Docker image linux/amd64, $PORT, SIMHOURS_* env vars, pushes to SIMHOURS_GIT_REMOTE | Sim Hours record, digest | (no interview) | [ ] |
| B10 | Docs | README, DESIGN, RELEASES, RESULTS, CLAIMS; every number from a script over run files | scripts/ + outputs | "Where does this number come from?" | [ ] |

## C. Friday (Fri 09:00 EAT onwards)
| # | Rubric line | File / feature | Evidence | Likely interview question | Status |
|---|---|---|---|---|---|
| C1 | Discovery | Ask every persona; ask about non-customer work (schedules), limits, errors, edge cases | Sim Hours question log | "What did persona X tell you that the request did not?" | [ ] |
| C2 | Outcomes | Friday product built by harness after 09:00 EAT, gated, released | RELEASES.md | "Show me the first Friday release commit and its gate result." | [ ] |
| C3 | Explanation | Debrief review: each miss -> cause -> fix -> why it works | notes from debrief | "Why did delivery X go wrong and how would you prevent it?" | [ ] |
| C4 | Cost | Use model only where judgement is needed; cost per delivery measured | RESULTS.md | "What does one delivery cost and who decided that?" | [ ] |

## D. Before submitting (each deadline)
- [ ] Key check on every commit: `git grep --cached -n -I -E "sk-or-v1|AQ\.Ab8|AIza|ghp_|github_pat_|-----BEGIN"; echo "check done"`
- [ ] CLAIMS.md lists every known gap honestly
- [ ] Interview rehearsal out loud with real numbers (Wed afternoon, Sat afternoon)
- [ ] Submit with at least 5 hours margin
