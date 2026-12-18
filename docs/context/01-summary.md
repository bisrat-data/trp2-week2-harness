# TRP2 Week 2: summary of the task, deliverables and deadlines

Written Mon 14 Dec 2026, 21:40 EAT. Source: the three Week 2 documents in
"Technical Challenge-20261214T182653Z-1-001.zip" (brief, Interim page, Final page), read in full,
plus TRP2-week1-handover.md. The zip held no slides, transcripts or Slack screenshots.

## The task in simple words

You build a **delivery harness**: a "contractor company" made of software.

- A client (played by Sim Hours) phones in an order: "build me an app that does X".
- Your harness acts like a **site engineer on a new job**: it interviews the client's people
  (ask_person, max 60 questions per order), writes down the design basis (the **mold**), and marks
  which items it assumed because nobody said (the **defaults**).
- It then hands the work to **subcontractors** (coding agents + models) stage by stage
  (analyse, plan, implement, evaluate), and keeps a **site diary** of every stage (the **ledger**:
  who, which model, tokens, cost, time, result, commit).
- An **independent inspector** (examiner) writes checks from the client's rules. The builders must
  never see these checks (like a contractor who never sees the inspector's test loads).
  A **gate** releases a version only if its checks pass.
- The harness then **runs the app** and passes live traffic (deliveries) to the live version,
  answers within the deadline, never does a side effect twice (no paying a refund twice), and
  records which version served each request.
- Halfway through, a **change order** arrives. The harness builds the new version, runs it beside the
  old one, switches traffic without dropping anything (blue-green), and reports it live.
- Guiderails: test mode only, budget + kill switch, money above a limit waits for a person's
  approval, and text inside a customer message is data, never an instruction.

Every run is scored next to a "no-app" run (a general AI agent with the same tools). Your app only earns
points if it beats that baseline.

## Two scenarios

| Scenario | Opens | What it is |
|---|---|---|
| Halden Trail (refund desk) | Mon 14 Dec 06:00 UTC = **Mon 09:00 EAT (already open)** | Fully solved in the brief: rules R1-R12, 10 worked examples, change order. ~40 tickets, 120 s deadline per delivery. |
| Friday's client (unknown app) | Fri 18 Dec 06:00 UTC = **Fri 09:00 EAT** | New client, rules only found by asking the right person. Longer, faster shift, errors, duplicates, a change order and non-customer work. |

Up to **3 runs per scenario**; you mark the one you submit (else the last closed run counts).
Each scenario **closes at its submission deadline**. A 5-minute **contract check** scenario can be run any time.

## Deliverables and deadlines (EAT = UTC+3)

| # | Submission | Kind | Due (UTC) | Due (EAT) |
|---|---|---|---|---|
| 1 | Interim: Halden Trail run | Sim Hours run, marked | Wed 16 Dec 20:00 | **Wed 16 Dec 23:00** |
| 2 | Final 1: run of Friday's scenario | Sim Hours run, marked | Sat 19 Dec 20:00 | **Sat 19 Dec 23:00** |
| 3 | Final 2: sandbox run | Container image pushed to your Sim Hours registry repo | Sat 19 Dec 20:00 | **Sat 19 Dec 23:00** |
| 4 | Final 3: the code | Repositories + links on submission page | Sat 19 Dec 20:00 | **Sat 19 Dec 23:00** |

Interviews with **Parrot** for #1, #2 and #4 (none for #3).

**Also this week (from the schedule, not the brief):** a separate **Delivery Challenge**. Introduction
Tue 15 Dec 14:00, **due Thu 17 Dec 23:00 EAT** on tenx, presented Fri 18 Dec 10:30-12:00. Document not received yet.
Daily standups 12:00-12:30 (Fri 10:30); technical tutorials Wed 16:00-17:00 and Thu 13:30-14:30.

### Final 3 contents (the code)
Harness repository:
- the harness + **README.md** (how to start it, registered coding harnesses and models, credit for reused code, your own parts marked)
- **DESIGN.md** (1-2 pages: front door, discovery and mold, stages and routing and why, where checks live and how builders are kept out, deployment and traffic channel, how a change goes live)
- **ledger/** (every stage run for every product)
- **conversations/** (Q&A logs behind each mold)
- **deliveries/** (per submitted Sim Hours run: each delivery, request id, serving version, status, time)
- **RELEASES.md** (each release: version, commit, time, Sim Hours run)
- **RESULTS.md** (cost and time per stage, per accepted change, per delivery; each routing change with reason and effect)
- **CLAIMS.md** (each claim + backing file, known gaps, a note to a client)

Each product repository (Halden Trail and Friday's client), **made by the harness**: mold, code, issues,
the commits named in RELEASES.md. Checks repository too, if checks live separately.
Submission page: harness repo link, product repo links, checks repo link, final commit, optional attachments.

### Final 2 container needs
- OCI image, linux/amd64, entrypoint serves the front door on `$PORT`
- model calls only through `SIMHOURS_MODEL_OPENAI_BASE_URL`, `SIMHOURS_MODEL_ANTHROPIC_BASE_URL`,
  `SIMHOURS_MODEL_API_KEY`, within `SIMHOURS_BUDGET_USD`
- product repos pushed to `SIMHOURS_GIT_REMOTE`, working files in `SIMHOURS_WORKDIR`
- no internet beyond the world, the model service, the git remote and a package mirror
- CPU/memory/disk/time limits: shown on the Sim Hours assignment page (**only Bisrat can read these**)

## Traps found while reading (important)

1. **The official rubric is already in the documents** (Interim page and Final page), with 1/3/5 text for
   every row. There are **no weights** in any document. See 02-rubric.md.
2. **Friday-product commits dated before Fri 06:00 UTC (09:00 EAT) score 1** on Build and traceability.
   The harness must create the Friday product itself, on Friday.
3. **Halden Trail closes Wed 23:00 EAT.** Final 3 wants a Halden product repo *made by the harness*, and
   RELEASES.md needs "the Sim Hours run it was made in". So the harness pipeline (not hand-written code)
   should build the Halden product **in the Wednesday run**, or that part of Final 3 is weak.
4. **A fabricated figure disqualifies the whole code submission**; a figure with no file scores zero on its row.
5. **A gap that grading finds and CLAIMS.md does not admit caps every row at 3.**
6. **Code you cannot explain scores 1 on its row.** Understanding is graded, not optional.
7. Product repos and issues must be created **by the harness under its own identity** (e.g. a GitHub App), not by you.
8. A delivery not answered in time is retried once with the same request_id, then counted missed.
9. approval.decided events can arrive twice; Sim Hours re-sends old requests under new ids at the end
   (consistency: same decision again).
10. Calls are signed: `X-SimHours-Signature: t=..,v1=HMAC-SHA256("<t>.<raw body>")` with the registration secret.

## What I could not find (only Bisrat can check)
- Sim Hours assignment pages: sandbox limits, registry repo, whether a model_gateway is offered and its budget.
- Any Slack announcements, slides or call transcripts for Week 2 (none were uploaded).
- Which MCP transport Sim Hours expects (the brief says "MCP server" at an https address; the contract
  check will show it).

## Official Slack clarifications (read Tue 15 Dec from Bisrat's screenshots)
Source: #all-announcement (Yabebal Fantaye) and #all-week-2 threads (Abdulhamid, Lead Tutor; Meklit Melkamu).
- **Signature = Standard Webhooks**, not the X-SimHours-Signature in the brief: headers webhook-id,
  webhook-timestamp, webhook-signature "v1,<base64 HMAC-SHA256>" over "<id>.<timestamp>.<raw body>",
  key = base64-decode of the part after "whsec_". Reject >300 s skew and repeated webhook-ids.
  **No bearer token** on calls to the harness. Factory/app tokens are bearer tokens when we call the world.
  -> DONE in code, commit a1d325a, tests/test_guard.py (7 tests).
- MCP over **Streamable HTTP**. Full contract with JSON schemas (incl. world fields webhook_secret,
  inbound_url, inbound_secret, the app's webhooks and health checks) **not shared yet**.
- Contract check **not live yet**; announced with harness registration. It calls every tool, repeats one
  delivery and one event, and sends a change order.
- World tool names: use the web page names (**view, ask_person**), not world_brief/world_ask/world_clock.
  Argument schemas come from the world's tools/list.
- **Halden Trail not open yet**; the worked example will be updated. Hold off building: $8 label,
  exchange/replacement steps, holiday window. Will NOT change: tickets arrive at deliver with an id to read
  the full ticket; approval decisions reach the app as **signed webhooks**; view gives brief and people;
  retries and "routine" are found by asking people.
- **No models from Sim Hours** in Halden or Friday runs: use own keys; free tiers are enough; cost per
  delivery is not scored there (only the sandbox run, Final 2, gives a model service).
- **Interim front door**: a model answering each delivery directly is fine on Wednesday and can still score 5.
- Hosting: laptop is fine, HTTPS transport with a public address (our ngrok) or a Relay transport.
- GitHub identity for product repos: a GitHub App or a separate bot account with its own token, **not
  the personal account**.
- **New harness repo** (not Week 1). Reusing the Week 1 plugin is optional.
- Deadlines 23:00 Addis time (20:00 UTC). **Attach evidence as files**: the grader cannot open links inside docs.
- Up to three Sim Hours runs, mark the one to be graded.

## Contract guide (Sim Hours Practice > Help, saved as contract-guide.txt, read Tue 15 Dec)
- Friday's scenario is named **larkspur-pantry**. Assigned scenarios and their worlds can be **previewed
  read-only before starting**. The guide's service list hints at its world: orders + subscriptions
  (skip/pause/cancel/swap), kitchen cutoffs and packing reports, schedule.packing_report jobs. Preview it
  (only Bisrat can) to prepare the harness, but write NO Friday product code before Fri 09:00.
- order_status.release is a version STRING ("1.0.0"). Halden amounts are in US cents.
- Check contract tests 11 rules: health, answers for all 4 tools, idempotent submit_order and deliver,
  duplicate_message, change, signature. Its world.mcp_url is synthetic: do not call it.
- factory-contract-check scenario: harness must call view, ask_person, mark_build_complete, answer deliver,
  apply the change order and call report_change_live.
- App webhooks (approval.decided, refund.settled) are POSTed to release.webhook_url, signed with
  world.webhook_secret, retried up to 4 times: deduplicate on webhook-id and event ids.
- helpdesk_get_ticket: read the top-level "text" field. Channel names without "#".
- A Personal MCP access token (swanpat_) can start runs and read debriefs (run_debrief) programmatically.
