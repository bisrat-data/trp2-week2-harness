# Pre-run checklist (each graded Sim Hours run)

We have 3 Halden runs and NO practice runs. A started run counts even if it crashes.
Tick each line (change [ ] to [x]) and commit this file before pressing Start.

Run: ______  Date/time (EAT): ______

## Code and tests
- [ ] `git pull` done; `git log --oneline -1` shows commit: ______
- [ ] `python -m pytest -q tests checks` -> all passed (number: ____)
- [ ] Laptop rehearsal (tests/e2e_local.py) passed after the last code change
- [ ] Predictions file for this run filled in and committed (docs/PREDICTIONS-...md)

## Laptop
- [ ] Charger plugged in; Windows sleep = Never; screen lock off for the run
- [ ] Windows Update paused; no other heavy program running (no Docker build, no browser with many tabs)
- [ ] Internet stable (not on a hotspot that may drop)

## Harness
- [ ] Old harness/relay windows closed (only one relay may run)
- [ ] New window: `cd ~/trp2-week2-harness && source .venv/bin/activate`
- [ ] Same window: `source ~/.trp2-secrets.env` (holds Sim Hours keys AND bot keys)
- [ ] Same window: `python -m harness.relay` -> shows "connected to relay"
- [ ] Sim Hours endpoint page shows HEALTHY
- [ ] Health check from Sim Hours answered (REPLIED lines in the relay window)

## During the run
- [ ] Do not restart the harness unless it crashed (restart is safe: state is on disk)
- [ ] Screenshot the endpoint page and the relay window at the start and the end (run `clear` first if any key could show)
- [ ] Write down the run id and start time above

## Ending the run (Slack, 15 Dec: Loza's run stayed "in progress" until she ended it)
- [ ] When the shift is over (no new deliveries; Sim Hours shows the shift finished), press **End run**
      in Sim Hours. A run is only closed and graded after it is ended.
- [ ] Sim Hours > My runs: the run shows a time under "Ended" (not "in progress"). Screenshot it.
- [ ] Choose the graded run (tutor Maedot, Slack 16 Dec): Sim Hours > Play > Assigned to you >
      Halden Trail > "Submit as final" on the run you want graded. If no run is marked, the LAST
      CLOSED run counts. So: mark the best run; and never start a later run you would not want graded
      unless you will mark an earlier one. Some students cannot see the button yet (tutors investigating):
      if it is missing, screenshot that and ask in #all-tenx-support.
- [ ] Endpoint runs do not appear on tenx (0 of 3 there is normal).
- [ ] Keep the relay running ~10 minutes after the end: late approvals or retries may still arrive.

## After the run
- [ ] Copy runs/ledger, runs/gates, runs/deploy/*/data and the relay log to evidence/ (keys check first)
- [ ] Fill "What happened" in the predictions file from those files only
- [ ] Key check, then commit:
      `git grep --cached -n -I -E "sk-or-v1|AQ\.Ab8|AIza|ghp_|gho_|ghs_|github_pat_|-----BEGIN|whsec_[A-Za-z0-9+/]{20}|swrelay\.v1\.[A-Za-z0-9]"; echo "check done"`
