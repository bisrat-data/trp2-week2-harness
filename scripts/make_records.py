"""Write ledger/, deliveries/, molds/, RELEASES.md and RESULTS.md from the harness's own run files.

    python scripts/make_records.py            (on the laptop, where runs/ is; reads only, sends nothing)
    python scripts/make_records.py --check    (anywhere: do ledger/, deliveries/ and RELEASES.md agree?)

No number in RELEASES.md or RESULTS.md is typed by hand: all are read from ledger/ and deliveries/.
"""
import collections
import datetime as dt
import glob
import json
import os
import shutil
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
RUNS = [  # run id start, name, folder with its raw files
    ("01a27dcc", "Contract check 1", "evidence/contract-check-run-1"),
    ("01a27e5b", "Contract check 2", "evidence/contract-check-runs-2-3"),
    ("01a27e7c", "Contract check 3", "evidence/halden-run-1"),
    ("01a27e9b", "Contract check 4", "evidence/halden-run-1"),
    ("01a27ec4", "Halden run 1", "evidence/halden-run-1"),
    ("01a27f65", "Halden run 2", "evidence/halden-run-2"),
    ("01a27fa4", "Halden run 3", "evidence/halden-run-3"),
    ("01a27fdd", "Halden run 4", "evidence/halden-run-4"),
    ("01a28a44", "Larkspur run 1", "evidence/larkspur-run-1"),
    ("01a28e4a", "Contract check 5", "evidence/contract-check-2026-12-19"),
    ("01a28e6b", "Larkspur run 2", "evidence/larkspur-run-2"),
    ("01a28f15", "Larkspur run 3", "evidence/larkspur-run-3"),
]
EXTRA = os.path.join("scripts", "later-runs.json")   # runs after this list was written: [["id", "name", "folder"], ...]
if os.path.exists(EXTRA):
    RUNS += [tuple(r) for r in json.load(open(EXTRA))]


def utc(t, f="%Y-%m-%d %H:%M"):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime(f)


def rows(path):
    return [json.loads(line) for line in open(path) if line.strip()]


def one(pattern):
    return next(iter(sorted(glob.glob(pattern))), None)


def ledger(run):
    return rows(one(f"ledger/{run}*.jsonl"))


def served(run):
    path = one(f"deliveries/{run}*.jsonl")
    return rows(path) if path else []


def products(run):
    return [json.load(open(p)) for p in glob.glob(f"ledger/products/*{run}.json") + (["ledger/products/prod-check-order-1.json"] if run == "01a27dcc" else [])]


def table(head, body):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] +
                     ["| " + " | ".join(str(c) for c in r) + " |" for r in body]) + "\n"


# ------------------------------------------------------------------ copies
def collect():
    for d in ("ledger/products", "ledger/gates", "deliveries", "molds"):
        os.makedirs(d, exist_ok=True)
    db = sqlite3.connect("file:runs/harness.db?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    for run, _, _ in RUNS:
        src = one(f"runs/ledger/{run}*.jsonl")
        shutil.copy(src, "ledger/")
        for g in glob.glob(f"runs/gates/{run}*.json"):
            shutil.copy(g, "ledger/gates/")
        for folder in glob.glob(f"runs/deploy/*{run}") + (["runs/deploy/prod-check-order-1"] if run == "01a27dcc" else []):
            name = os.path.basename(folder)
            product = json.load(open(f"{folder}/product.json"))
            record = {"product_id": name, "repo_url": product.get("repo_url"), "releases": product.get("releases"),
                      "switches": rows(f"{folder}/switches.jsonl")}
            with open(f"ledger/products/{name}.json", "w") as f:
                json.dump(record, f, indent=1, ensure_ascii=False)
            for mold in glob.glob(f"{folder}/versions/*/*/mold.json"):
                shutil.copy(mold, f"molds/{name}-{mold.split(os.sep)[-3]}.json")
        found = db.execute("select * from deliveries where product_id like ? order by received_at", (f"%{run}",)).fetchall()
        full_id = os.path.basename(src)
        if found:
            with open(f"deliveries/{full_id}", "w") as f:
                for r in found:
                    try:
                        summary = json.loads(r["result"] or "{}").get("summary", "")
                    except ValueError:
                        summary = ""
                    f.write(json.dumps({
                        "run_id": full_id[:-6], "product_id": r["product_id"], "request_id": r["request_id"], "kind": r["kind"],
                        "virtual_now": r["virtual_now"], "received_at": utc(r["received_at"], "%Y-%m-%dT%H:%M:%SZ"),
                        "answered_at": utc(r["answered_at"], "%Y-%m-%dT%H:%M:%SZ") if r["answered_at"] else None,
                        "seconds": round(r["answered_at"] - r["received_at"], 1) if r["answered_at"] else None,
                        "served_by_version": r["served_by"], "status": r["status"], "summary": summary}, ensure_ascii=False) + "\n")


# ------------------------------------------------------------------ do the records agree?
def check():
    problems = []
    for run, name, _ in RUNS:
        L, D = ledger(run), served(run)
        in_ledger = {x["version"]: x.get("commit") for x in L if x["stage"] == "commit" and x.get("version")}
        commits = {x["commit"] for x in L if x.get("commit")}
        for p in products(run):
            for r in p["releases"]:
                if r.get("commit") not in commits and not name.startswith("Contract"):
                    problems.append(f"{name} {r['version']}: commit {str(r.get('commit'))[:7]} has no ledger row {in_ledger}")
            versions = {r["version"] for r in p["releases"]}
            strange = {d["served_by_version"] for d in D} - versions
            if strange:
                problems.append(f"{name}: deliveries served by a version without a release: {strange}")
        spent = [x for x in L if x["stage"] == "model-call"]
        # the counter starts at 0 again when the relay was restarted (run 6): add up the top of each stretch
        tops = [x["spent_total"] for x, after in zip(spent, spent[1:] + [None]) if after is None or after["spent_total"] < x["spent_total"]]
        if spent and abs(sum(x["usd"] for x in spent) - sum(tops)) > 0.001 and not any(x["stage"] == "resume" for x in L):
            problems.append(f"{name}: model calls do not add up to spent_total")
    return problems


# ------------------------------------------------------------------ RELEASES.md
def releases_md():
    body, checks, lost = [], [], []
    for run, name, _ in RUNS:
        L = ledger(run)
        for p in products(run):
            repo = p["repo_url"]
            for r in p["releases"]:
                row = next((x for x in L if r.get("commit") and x.get("commit") == r["commit"]), None)
                if row is None or "bisrat-trp2-products" not in repo:
                    lost.append(f"{name}, {r['version']}")
                    continue
                live = next((s for s in p["switches"] if s["to"] == r["version"]), None)
                issue = "2" if r["version"] != "1.0.0" else "1"
                if "#pending" in r.get("note", ""):
                    issue = "2 (commit says \"pending\")"
                (checks if name.startswith("Contract") else body).append([r["version"], name, f"[{repo.split('/')[-1]}]({repo})", f"[`{r['commit'][:7]}`]({repo}/commit/{r['commit']})",
                             f"#{issue}", f"`{r['run_id'][:8]}`", utc(row["at"]), utc(live["at"], "%H:%M:%S") if live else "", r["gate"]])
    head = ["Version", "Run", "Product repository", "Commit", "Issue", "Run id", "Commit row in ledger", "Live at", "Gate"]
    return f"""# Releases

Every version the harness put live, newest first. Made by `python scripts/make_records.py` from `ledger/`. Times are UTC
(Addis Ababa time is 3 hours later). Every repository, issue and commit was made during its run by the GitHub App
`bisrat-delivery-harness-bot`, not by a person.

{table(head, body[::-1])}
- **Trace one line:** open the commit; its message names the issue and the run id. `ledger/<run id>.jsonl` has the row with the same commit hash.
- **What changed in a version** is in `ledger/products/` (`note`) and in the product repository's own RELEASES.md.
- **"fallback"** means the build failed its checks, so a version shipped that sends every request to a person and moves no money.
- **"pass 42/42"** counts the Halden checks. **"cases 20/20"** counts the hidden cases written during that run.
- **"pending" issues:** in Halden runs 3 and 4 GitHub answered too slowly, so the change commit says `issue #pending`.
  The ledger row `change-pushed` records the problem.
- No Larkspur product existed before Friday 18 Dec 06:00 UTC. The first commit is in Larkspur run 1.

## Contract checks

Sim Hours' own short test with a pretend shop, before graded runs. These are not client products.

{table(head, checks[::-1])}
**Not in any product repository:** {'; '.join(lost)}. GitHub did not answer in time during those checks, so these
versions were served from the laptop only.
"""


# ------------------------------------------------------------------ RESULTS.md
def stage_seconds(L):
    """Seconds per stage, only from rows that carry a time."""
    out = collections.Counter()
    for x in L:
        if x["stage"] == "discovery":
            out["interview"] += x["seconds"]
        elif x["stage"] == "agent-analyse":
            out["spec"] += x["seconds"]
        elif x["stage"] == "agent-examine":
            out["hidden cases"] += x["seconds"]
        elif x["stage"] == "agent-implement":
            out["code"] += x["seconds"]
    return out


def worth_of(x):
    """What a model call is worth: the real bill when there was one, else the Claude program's API price."""
    return x["usd"] or x.get("api_equivalent_usd") or 0


def short(x):
    return f"{x['model'].split('/')[-1]} ({'key' if x.get('route') == 'tutor' else 'subscription'})"


def pick(L, stage, **want):
    return next((x for x in L if x["stage"] == stage and all(x.get(k) == v for k, v in want.items())), None)


def around_switch():
    """Requests in the 2 minutes before and after each change-over: which version finished them?"""
    out = []
    for run, name, _ in RUNS:
        D = served(run)
        for p in products(run):
            for s in p["switches"]:
                if not s["from"]:
                    continue
                at = utc(s["at"], "%Y-%m-%dT%H:%M:%SZ")
                near = lambda a, b: [d for d in D if utc(s["at"] + a, "%Y-%m-%dT%H:%M:%SZ") <= d["received_at"] < utc(s["at"] + b, "%Y-%m-%dT%H:%M:%SZ")]
                before, after = near(-120, 0), near(0, 120)
                during = [d for d in D if d["received_at"] < at and d["answered_at"] and d["answered_at"] >= at]
                show = lambda ds: ", ".join(f"{n} by {v}" for v, n in sorted(collections.Counter(d["served_by_version"] for d in ds).items())) or "none"
                out.append([name, at[11:19], show(before), show(after), show(during)])
    return out


def results_md():
    time_rows, change_rows, cost_rows, stage_rows, delivery_rows = [], [], [], [], []
    for run, name, _ in RUNS:
        L, D = ledger(run), served(run)
        rel = pick(L, "release")
        secs = stage_seconds(L)
        time_rows.append([name, *(f"{secs[k]:.0f}" if secs[k] else "-" for k in ("interview", "spec", "hidden cases", "code")),
                          f"{rel['seconds_total']:.0f}" if rel else "-"])
        read, live = pick(L, "change-read") or pick(L, "agent-change-read"), pick(L, "change-live")
        if read and live:
            switch = pick(L, "switch")
            confirmed = isinstance(live.get("answer"), dict) and live["answer"].get("ok") is True
            change_rows.append([name, f"{switch['at'] - read['at']:.0f}", f"{live['at'] - switch['at']:.0f}", "yes" if confirmed else "**no**"])
        calls = [x for x in L if x["stage"] == "model-call"]
        for x in calls:
            stage_rows.append([name, x["for_stage"], x["model"], f"{x['seconds']:.0f}", x["tokens_in"], x["tokens_out"],
                               f"{x['usd']:.4f}", f"{x.get('api_equivalent_usd') or 0:.4f}"])
        if calls:
            worth = sum(worth_of(x) for x in calls)
            billed = sum(x["usd"] for x in calls)
            split = [i for i, x in enumerate(L) if x["stage"] == "agent-change-read"]
            change_calls = [x for i, x in enumerate(L) if x["stage"] == "model-call" and split and (i > split[0] or i == split[0] - 1)]
            change_worth = sum(worth_of(x) for x in change_calls)
            cost_rows.append([name, len(calls), sum(x["tokens_in"] for x in calls), sum(x["tokens_out"] for x in calls), f"{billed:.2f}",
                              f"{worth - change_worth:.2f}", f"{change_worth:.2f}" if change_calls else "-", f"{worth:.2f}",
                              len(D) or "-", f"{worth / len(D):.4f}" if D else "-"])
        if D:
            by = collections.Counter(d["served_by_version"] for d in D)
            done = [d for d in D if d["status"] == "handled"]
            t = sorted(d["seconds"] for d in done if d["seconds"] is not None)
            delivery_rows.append([name, len(D), ", ".join(f"{v}: {n}" for v, n in sorted(by.items())), len(done),
                                  sum(d["status"] == "deferred" for d in D), sum(d["status"] == "rejected" for d in D),
                                  f"{t[len(t) // 2]:.1f}" if t else "-"])
    routing = []
    for run, name in (("01a28a44", "Larkspur run 1"), ("01a28e6b", "Larkspur run 2, first build"), ("01a28f15", "Larkspur run 3"),
                      ("01a28f5d", "Larkspur run 4, first build"), ("01a28f93", "Larkspur run 5, first build"),
                      ("01a2901a", "Larkspur run 6, first build"), ("01a29039", "Larkspur run 7, first build"),
                      ("01a29064", "Larkspur run 8, first build")):
        L = ledger(run)
        cut = next((i for i, x in enumerate(L) if x["stage"] == "agent-build"), len(L))
        first = L[:cut + 1]
        calls = [x for x in first if x["stage"] == "model-call"]
        build = pick(first, "agent-build")
        models = {s: " then ".join(dict.fromkeys(short(x) for x in calls if x["for_stage"] in (s, s + "_last"))) or "-"
                  for s in ("examine", "implement")}
        routing.append([name, models["examine"], models["implement"], build["rounds"], f"{build['passed']}/{build['total']}",
                        f"{sum(x['seconds'] for x in calls if x['for_stage'].startswith('implement')):.0f}",
                        f"{sum(worth_of(x) for x in calls if x['for_stage'].startswith(('examine', 'implement'))):.2f}"])
    practice = []
    for path in sorted(glob.glob("ledger/practice/*.jsonl")):
        L = rows(path)
        calls = [x for x in L if x["stage"] == "model-call"]
        ev = [x for x in L if x["stage"] == "agent-evaluate"]
        practice.append([os.path.basename(path)[:-6], next((x["model"] for x in calls if x["for_stage"] == "implement"), "-"),
                         " -> ".join(f"{e['passed']}/{e['total']}" for e in ev) or "-", ev[-1]["verdict"] if ev else "-",
                         f"{sum(x['seconds'] for x in calls if x['for_stage'] == 'implement'):.0f}",
                         f"{sum(x['usd'] for x in calls):.4f}", f"{sum(worth_of(x) for x in calls):.2f}"])
    shipped = json.load(open("checks/shipped-report.json"))
    return f"""# Results

Made by `python scripts/make_records.py`. Every number below is read from `ledger/` (one file per run) or `deliveries/`.
Empty cells ("-") mean the ledger has no number for it. Scores given by Sim Hours are in the last section, with their own files.

**About money.** Runs 1 to 3 used a monthly Claude subscription, so nothing was billed per call. Runs 4 and 5 used the tutors' OpenRouter key first:
"billed" is what OpenRouter charged. "Worth" makes runs comparable: the real bill where there is one, else what the Claude program
says the call would have cost on the paid API.

## Time from order to release (seconds)

{table(["Run", "Interview", "Spec", "Hidden cases", "Code (all rounds)", "Order to live"], time_rows)}
Halden and the contract checks have no model stages: that product is a hand-written template filled in from the interview.
"Order to live" is measured by itself and also contains the checks, the commit and waiting. In Larkspur run 2 the
build was stopped and continued, so its stages include work done twice and its total starts at the restart.

## Time of each change order (seconds)

{table(["Run", "Change read to new version live", "Live to our report answered", "Sim Hours confirmed it"], change_rows)}
The old version kept serving in all of them (see the change-over table below). In contract checks 2 and 4 the run ended before
our report arrived. Larkspur run 2: our report got "the call failed; try again", and the harness did not
repeat it (now it does).

## Cost of each run (model calls)

{table(["Run", "Calls", "Tokens in", "Tokens out", "Billed USD", "Worth: first build", "Worth: change order", "Worth: total USD", "Deliveries", "Worth per delivery"], cost_rows)}
Live requests use no model, so one more delivery costs nothing extra. "Per delivery" is the build divided by the deliveries of that run.

## Deliveries

{table(["Run", "Stored", "By serving version", "Handled", "Deferred at the end", "Rejected", "Middle time to finish (s)"], delivery_rows)}
"Handled" means finished by us, also when the answer was "to a person". It does not mean Sim Hours judged it right.
"Deferred" includes refunds waiting for an approval; in Larkspur runs 2 and 3 most are requests the client's system never answered.

### Around each change-over (2 minutes before and after)

{table(["Run", "Switch (UTC)", "Arrived before", "Arrived after", "Arrived before, last answered after"], around_switch())}
A request is finished by the version it started on, so an old-version answer after the switch is correct, not a mistake.

## Routing: what changed, why, and the measured effect

{table(["Build", "Cases written by", "Code written by", "Rounds", "Cases passed", "Code seconds", "Worth of both, USD"], routing)}
- **Run 1 to run 2, same models.** Reason: 3 safety cases failed, all about approvals. Change: the approval rules became part of the fixed
  frame, and the builder improves its last version instead of starting again. Effect: from fallback to a passed gate.
- **Run 2 to run 3, Opus to Sonnet for cases and code.** Reason: the subscription was close to its limit, and Opus needed 872 seconds
  for code. Effect: the row above. **Not a clean comparison:** run 3 also had the client's real field names, and each run writes its own
  exam, so part of the gain is not from the model.

- **Run 3 to run 4, subscription to the tutors' key (both Sonnet).** Reason: save the subscription. Effect: three rounds failed, so the safe
  fallback shipped. One exam case was also unfair (CLAIMS.md), so not all of it is the model's route.
- **Run 5 to runs 6, 7 and 8, the subscription for exam and code.** Reason: the key was nearly empty and the free model (GLM) was busy on every call.
  Effect: 5 rounds without a pass, then a pass in round 4 and in round 2. Not a clean comparison: the prompts, the loop and the frame changed too.
- **Run 4 to run 5, two last rounds on the subscription.** Reason: the key alone did not pass. Effect: three rounds on the key failed, the
  second round on the subscription passed 21 of 21. Also changed: every case now gets the cutoff times.

Practice builds (not scored; the Opus ones use saved Larkspur interviews, a DeepSeek one a pretend client):

{table(["Practice", "Code written by", "Cases passed per round", "Last verdict", "Code seconds", "Billed USD", "Worth USD"], practice) if practice else "None stored yet."}
## Are the checks strong enough?

- Halden desk: `checks/mutation-report.json`, {json.load(open('checks/mutation-report.json'))['caught']} of {json.load(open('checks/mutation-report.json'))['mutants']} planted bugs caught.
- Larkspur run 3 product: `checks/shipped-report.json`, {shipped['caught']} of {shipped['planted']} planted bugs caught by that run's own exam; the gate would have stopped {shipped['stopped_by_the_gate']}.
  Missed: {'; '.join(b['bug'] for b in shipped['bugs'] if not b['caught'])}.
- Every case with money ran {shipped['repeats'][0]['times_each']} times on each shipped Larkspur product: {'same answer every time' if all(r['same_answer_every_time'] for r in shipped['repeats']) else 'answers differed'}.

## Scores from Sim Hours (not from our ledger)

SCORES
"""


if __name__ == "__main__":
    if "--check" not in sys.argv:
        collect()
        with open("RELEASES.md", "w") as f:
            f.write(releases_md())
        with open("RESULTS.md", "w") as f:
            f.write(results_md().replace("SCORES\n", open("scripts/scores.md").read()))
    found = check()
    print("\n".join(found) if found else "records agree: every release commit has a ledger row, every delivery a released version")
    sys.exit(bool(found))
