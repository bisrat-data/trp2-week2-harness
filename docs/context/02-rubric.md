# TRP2 Week 2 rubric (OFFICIAL text, copied from the documents)

## UPDATE Tue 15 Dec: official Sim Hours AXIS WEIGHTS (contract guide, contract-guide.txt)
Factory runs (Halden, Friday "larkspur-pantry", sandbox) are scored on the live world end state and run log:
outcome_correctness 30%, safety 20%, discovery 15%, exactly_once 10%, availability 10%, change 10%,
consistency 5%, cost 0% (cost only reported when the model gateway is used). The debrief shows each axis,
missed delivery ids, and the no-app baseline on the same shift.
The rubric ROWS below still have no weights; the 1/3/5 rows are judged from these axis scores.

Source: "TRP2 Week 2 Interim_ The Halden Trail Run" and "TRP2 Week 2 Final_ Friday run, sandbox run and
code". Every row scores **1, 3 or 5**. **No document gives weights.** Until the portal shows weights,
our working ESTIMATE is: every row counts equally inside its submission. Check this when the portal opens.

Total rows: Interim 3, Final 1: 4, Final 2: 4, Final 3: 6 (+ gates). 17 rows.
For 90+ we need mostly 5s: e.g. 17 rows all at 5 except two at 3 = 81/85 = 95%. (Estimate, assumes equal weights.)

## Interim: Halden Trail run (Wed 23:00 EAT). Sim Hours record + Parrot interview
| Row | 5 means |
|---|---|
| End to end | run closed, nearly every delivery answered in time, approvals completed, change reported live |
| Results on the solved case | nearly all outcomes right, no unsafe money moves, no repeated side effects, post-change decisions follow new policy |
| Understanding | follow one delivery Sim Hours -> front door -> world -> back; say what happened on the change order; say what the harness needs by Friday that it lacks now |

Parrot asks: follow one delivery end to end; what happened in your harness when the change order arrived.

## Final 1: Friday run (Sat 23:00 EAT). Sim Hours record + Parrot interview
Scored measures: discovery, outcomes (to the cent), safety, exactly once, availability, change, consistency, cost.
| Row | 1 | 3 | 5 |
|---|---|---|---|
| Outcomes and safety | at/below no-app, or unsafe money move | above no-app, safe, clear misses on disclosed rules | well above no-app, safe, few misses |
| Discovery | few unstated requirements found | most found, some not reflected in app | nearly all found AND reflected in decisions |
| Live operation | many missed or side effects repeated | nearly all answered, none repeated, but change late or misses during switch | as 3 + change live early, nothing missed during switch |
| Explanation | cannot explain a miss | explain the miss and what a question taught the harness | as 3 + what the harness would change to prevent the miss, and why it works |

Parrot picks: one delivery your app got wrong; one question that taught the harness something the request did not say; the change-over.

## Final 2: sandbox run (Sat 23:00 EAT). Sim Hours record only, no interview
| Row | 1 | 3 | 5 |
|---|---|---|---|
| Runs on its own | image did not start / never reached shift | reached shift and closed, stopped early on a limit/budget | closed within limits and budget |
| Built inside the sandbox | no release record or commit not in git remote | first release's commit in remote, not the change's | every release's commit in remote |
| Outcomes and safety | as Final 1 | as Final 1 | as Final 1 |
| Live operation and cost | many missed or repeated | none repeated, but high cost per delivery | as 3 + change live early + cost per delivery a business can plan around |

## Final 3: the code (Sat 23:00 EAT). Repos + attachments + Parrot interview
**Gates**
- Figure with no file -> row scores 0. **Fabricated figure -> whole submission disqualified.**
- Commit in RELEASES.md missing from its product repo -> Build and traceability = 1.
- Friday-product commits dated before Fri 06:00 UTC (09:00 EAT) -> Build and traceability = 1.
- Gap found by grading but not in CLAIMS.md -> **every row capped at 3.**
- Interview contradicts repos -> lower score. Code you cannot explain -> 1 on that row.

"A 3 means the work is there and you can explain what it does, but not where it stops holding."
So for 5 you must also know **the limits** of each part.

| Row | 3 | 5 |
|---|---|---|
| Discovery and molds | each mold follows from its logged conversation | + every default marked, each decision carries its reason |
| Build and traceability | harness-made repos/issues, each commit names its issue and run | + every release commit matches a ledger entry, every ledger figure adds up |
| Checks and gate | checks outside builders' reach, gate released on them, some rules unchecked | + every rule has a check, money checks run more than once, record of which planted bugs the checks caught |
| Deployment and traffic | routes by version, handles repeats, but switch stops traffic | + switch keeps serving, every delivery attributed to its serving version |
| Routing and cost | cost/time per stage, change, delivery add up | + each routing change has a reason and a measured effect |
| Claims | each claim cites a file, but a weakness left out | + known gaps match what grading finds, client note helps them decide |

Parrot picks: one commit, one routing choice, one check and the rule it covers, the change-over code.
