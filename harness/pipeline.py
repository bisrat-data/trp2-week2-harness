"""The order pipeline: what the harness does in the background after submit_order.

new_product: discovery (view + ask_person, logged) -> mold (each value cites its source) ->
             product repo by the bot (issue + commit naming the run) -> gate (hidden checks) ->
             deploy + switch traffic -> mark_build_complete with the product repo's commit.
change:      read the change order -> issue -> new mold version -> gate -> deploy beside the
             live version -> switch (blue-green) -> report_change_live.
If the gate fails, nothing goes live and order_status says why.
"""

import asyncio
import json
import logging
import os
import subprocess
import time

from harness import agent_build, factory, live, models, store
from harness.backoff import keep
from harness.github_app import GitHubApp
from harness.world import WorldDown, is_error, open_world, run_folder

log = logging.getLogger("pipeline")

HARNESS_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_QUESTIONS_PER_PERSON = 3
MAX_QUESTIONS_TOTAL = 24  # the world allows 60 per order; keep most for later, targeted questions
MAX_QUESTIONS_AGENT = 50  # new client: suggested questions + model-written follow-ups, under the 60 limit


def harness_commit() -> str:
    try:
        return subprocess.check_output(["git", "-C", HARNESS_ROOT, "rev-parse", "HEAD"], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        return "0000000"


def find_people(view: dict) -> list[dict]:
    """The brief's people list. Field names from the contract guide: id, display_name, role,
    suggested_questions. We also accept a few likely spellings. Sim Hours wraps answers as
    {"ok", "data": {"response": ...}} (seen 16 Dec), so look inside those too."""
    for inner in ("data", "response"):
        if isinstance(view, dict) and isinstance(view.get(inner), dict) and not any(
                isinstance(view.get(k), list) for k in ("people", "personas", "persons")):
            view = view[inner]
    for key in ("people", "personas", "persons"):
        if isinstance(view.get(key), list):
            return view[key]
    return []


def log_conversation(product_id: str, order_id: str, entry: dict) -> None:
    """conversations/<product_id>/<order_id>.jsonl: the Q&A that a mold must follow from."""
    folder = os.path.join(os.environ.get("CONVERSATIONS_DIR", os.path.join(HARNESS_ROOT, "conversations")), product_id)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, f"{order_id}.jsonl"), "a") as f:
        f.write(json.dumps(entry) + "\n")


# Targeted questions by the person's role (guide: "ask specific questions naming the topic you
# need; vague questions get vague answers"). Used after a person's own suggested questions.
ROLE_QUESTIONS = [
    (("operation", "head", "owner", "success"), [
        "What share of routine tickets should close without your team, and which tickets must always go to a person?",
        "Which situations count as a policy breach for you, and what should the app never do?"]),
    (("finance", "money", "account"), [
        "What is the exact refund approval limit, is a refund exactly at the limit allowed without approval, and in which channel?",
        "Which fees are deducted from a refund (for example a return label), and is the original shipping ever refunded?"]),
    (("support", "lead", "customer"), [
        "What are the exact return windows in days, and how do you count the day of delivery?",
        "How should replies to customers be written and signed, and must they name the policy rule?"]),
    (("it", "system", "tech", "engineer"), [
        "Which errors or outages should the app expect from the help desk or payments, and how should it retry?",
        "How do approval decisions reach the app, and can the same event arrive twice?"]),
]


def role_questions(person: dict) -> list[str]:
    role = f"{person.get('role', '')} {person.get('display_name', '')}".lower()
    for words, questions in ROLE_QUESTIONS:
        if any(w in role.split() or w in role for w in words):
            return questions
    return ["What rules, with exact numbers, should the app follow in your area?"]


async def discover(w, product_id: str, order_id: str, people: list[dict], generic: bool = False) -> int:
    asked = 0
    for person in people:
        pid = person.get("id") or person.get("persona_id")
        own = [str(q) for q in (person.get("suggested_questions") or [])]
        questions = (own[:MAX_QUESTIONS_PER_PERSON] + ([] if generic else [q for q in role_questions(person) if q not in own]))[:4]
        for question in questions:
            if asked >= MAX_QUESTIONS_TOTAL:
                return asked
            answer = await w.call("ask_person", {"persona_id": pid, "question": str(question)[:500]})
            asked += 1
            log_conversation(product_id, order_id, {
                "at": time.time(), "persona_id": pid, "role": person.get("role"),
                "question": question, "answer": answer,
                "why": "suggested question from view" if question in own else "targeted question for this role"})
    return asked


async def work_on_order(order_id: str) -> None:
    order = store.get_order_payload(order_id) or {}
    saved = store.get_order(order_id) or {}
    product_id = saved.get("product_id") or order_id
    world = order.get("world") or {}
    url = str(world.get("mcp_url", ""))
    local_test = os.environ.get("HARNESS_LOCAL_TEST_WORLD") == "1" and url.startswith("http://127.0.0.1")
    if not (url.startswith("https://") or local_test):
        # Contract guide: during "Check contract" the world address is synthetic. Do not call it.
        store.update_order(order_id, note="synthetic world (contract check): no background work")
        return
    try:
        if order.get("kind") == "change":
            await apply_change(order_id, order, product_id, world)
        else:
            await build_new_product(order_id, order, product_id, world)
    except Exception as exc:
        log.exception("order %s failed", order_id)
        store.update_order(order_id, state="failed", note=f"{type(exc).__name__}: {str(exc)[:300]}")


def product_meta_path(product_id: str) -> str:
    return os.path.join(live.product_dir(product_id), "product.json")


def save_meta(product_id: str, meta: dict) -> None:
    os.makedirs(live.product_dir(product_id), exist_ok=True)
    with open(product_meta_path(product_id), "w") as f:
        json.dump(meta, f, indent=2)


def load_meta(product_id: str) -> dict:
    with open(product_meta_path(product_id)) as f:
        return json.load(f)


def open_repo(name: str, run_id: str, description: str, patience_s: int = 300):
    """The product repo via the GitHub App. A product repo made by the bot is REQUIRED for grading,
    so during the build (which may take hours) we keep trying for up to patience_s seconds.
    Returns None (and says why) only after that, or at once if the App settings are missing."""
    deadline, last = time.time() + patience_s, ""
    while True:
        try:
            repo = factory.make_repo(name, run_id)
            repo.create(description)
            return repo, ""
        except SystemExit as exc:  # App settings missing: retrying will not help
            log.error("product repo unavailable: %s", exc)
            return None, f"SystemExit: {str(exc)[:200]}"
        except Exception as exc:
            last = f"{type(exc).__name__}: {str(exc)[:200]}"
            if time.time() > deadline:
                log.error("product repo unavailable after %d s: %s", patience_s, last)
                return None, last
            log.warning("product repo not ready (%s); trying again in 15 s", last)
            time.sleep(15)


# Larkspur run 2 (19 Dec): the model asked Roisin about approvals but not Aoife, and Aoife's "300.00 or more
# need my approval" was never heard. So every person is asked these, whatever the model thinks of.
CORE_QUESTIONS = ["What needs your approval?", "Which cases should come to you?", "What tone and template should replies to customers use?",
                  "What do we do when a whole order never arrives?"]
QUESTION_LIMIT = 59   # the world allows 60 per order


async def ask_everyone(w, run_id: str, product_id: str, order_id: str, people: list[dict]) -> int:
    """Ask each person the core questions, except those already asked (after a restart)."""
    before = factory.conversation_lines(product_id, order_id)
    done, asked = {(c.get("persona_id"), c.get("question")) for c in before}, 0
    for question in CORE_QUESTIONS:
        for person in people:
            pid = person.get("id") or person.get("persona_id")
            if (pid, question) in done or len(before) + asked >= QUESTION_LIMIT:
                continue
            try:
                answer = await w.call("ask_person", {"persona_id": pid, "question": question})
            except WorldDown as exc:
                factory.ledger(run_id, "question-failed", persona_id=pid, reason=str(exc)[:200])
                continue
            asked += 1
            log_conversation(product_id, order_id, {"at": time.time(), "persona_id": pid, "role": person.get("role"),
                                                    "question": question, "answer": answer, "why": "core question for every person"})
    return asked


def resume_orders(max_age_hours: float = 6) -> list[str]:
    """After a harness restart: continue the newest build that was not finished. Answers already given are
    kept (conversations/), only the rest is done again. Change orders are not continued (see CLAIMS.md)."""
    found = []
    for order_id, kind, state, updated_at in store.newest_orders(1):
        if (kind != "change" and state in ("queued", "discovering", "building", "testing", "deploying")
                and time.time() - updated_at < max_age_hours * 3600):
            log.warning("RESUME order %s (was %s)", order_id, state)
            factory.ledger((store.get_order(order_id) or {}).get("run_id") or "", "resume", order_id=order_id, was=state)
            keep(work_on_order(order_id))
            found.append(order_id)
    return found


async def build_new_product(order_id: str, order: dict, product_id: str, world: dict) -> None:
    run_id = order.get("run_id") or ""
    t0 = time.time()
    store.update_order(order_id, state="discovering", stage="discovery", note="reading the brief")
    async with open_world(world, order_id, "factory") as w:
        listing = await w.save_tool_list()
        view = await w.call("view")
        for wait in (2, 5, 10):  # the view can fail early in a run; try again before giving up
            if not is_error(view):
                break
            log.warning("view failed (%s); retrying in %d s", json.dumps(view)[:300], wait)
            await asyncio.sleep(wait)
            view = await w.call("view")
        factory.ledger(run_id, "view", order_id=order_id, ok=not is_error(view),
                       error=view.get("error") if is_error(view) else None)
        with open(os.path.join(run_folder(order_id), "view.json"), "w") as f:
            json.dump(view, f, indent=2)
        people = find_people(view)
        mode = build_mode(view)
        earlier = len(factory.conversation_lines(product_id, order_id)) if mode == "agent" else 0
        asked = 0 if earlier else await discover(w, product_id, order_id, people, generic=(mode == "agent"))
        if mode == "agent":
            asked += await ask_everyone(w, run_id, product_id, order_id, people)
        if mode == "agent" and not earlier:
            asked += await discover_more(w, run_id, product_id, order_id, view, people, budget=MAX_QUESTIONS_AGENT - asked)
        factory.ledger(run_id, "discovery", order_id=order_id, questions=asked, questions_before_restart=earlier,
                       people=len(people), mode=mode,
                       seconds=round(time.time() - t0, 1), evidence=f"conversations/{product_id}/{order_id}.jsonl")
        if mode == "agent":
            await build_with_agents(w, order_id, order, product_id, run_id, view, people, listing, t0)
            return

        # ---- mold + product repo (built by the bot, during this run) ----
        store.update_order(order_id, state="building", stage="mold", note=f"asked {asked} questions")
        name = factory.repo_name(order.get("client_name", ""), run_id)
        repo, repo_problem = await asyncio.to_thread(
            open_repo, name, run_id, f"Refund desk for {order.get('client_name', 'client')} (run {run_id})")
        work = repo.dir if repo else os.path.join(factory.WORKDIR, "product-repos", name)
        os.makedirs(work, exist_ok=True)
        factory.copy_template(work)
        mold = factory.write_mold(product_id, order_id, os.path.join(work, "refund_desk", "mold.json"))
        issue = 0
        if repo:
            issue = await asyncio.to_thread(repo.issue, "Build refund desk 1.0.0 from the mold", (
                f"Run `{run_id}`, order `{order_id}`.\n\nMold values: "
                + ", ".join(f"{k}={v['value']}" for k, v in mold["policy"].items())
                + f"\n\nNot confirmed in conversation (policy page only): {mold['not_confirmed_in_conversation']}"))
        factory.ledger(run_id, "mold", order_id=order_id, issue=issue, unconfirmed=mold["not_confirmed_in_conversation"])

        # ---- gate (hidden checks) ----
        store.update_order(order_id, state="testing", stage="gate")
        verdict = await asyncio.to_thread(factory.gate, work, "1.0.0", run_id)
        factory.ledger(run_id, "gate", order_id=order_id, version="1.0.0", verdict=verdict["verdict"],
                       passed=verdict["passed"], failed=verdict["failed"], evidence=verdict["file"])
        if verdict["verdict"] != "pass":
            store.update_order(order_id, state="failed", stage="gate",
                               note=f"gate failed: {verdict['failing'][:3]}")
            return

        with open(os.path.join(work, "README.md"), "w") as f:
            f.write(f"# {name}\n\nRefund desk built by the delivery harness (bot) for run `{run_id}`.\n"
                    "Rules: refund_desk/rules.py. Design basis: refund_desk/mold.json. Releases: RELEASES.md.\n")
        rows = [{"version": "1.0.0", "date": time.strftime("%Y-%m-%d %H:%M", time.gmtime()), "run_id": run_id or "none",
                 "order_id": order_id, "gate": f"pass {verdict['passed']}/{verdict['total']}",
                 "note": f"built by harness during run (issue #{issue})"}]
        sha, repo_url = harness_commit(), os.environ.get("HARNESS_REPO_URL", "https://github.com/bisrat-data/trp2-week2-harness")
        if repo:
            # Commit locally first (no network), so the release can name a real product commit even
            # if GitHub is slow; then push, and keep pushing in the background if it fails now.
            sha = await asyncio.to_thread(repo.commit, f"Refund desk 1.0.0 (issue #{issue}; run {run_id}; order {order_id})")
            repo_url = repo.url
            rows[0]["commit"] = sha
            with open(os.path.join(work, "RELEASES.md"), "w") as f:
                f.write(factory.releases_text(rows))
            await asyncio.to_thread(repo.commit, f"RELEASES.md: 1.0.0 is {sha[:7]} (closes #{issue}; run {run_id})")
            try:
                await asyncio.to_thread(repo.push)
            except Exception as exc:
                repo_problem = f"push delayed: {str(exc)[:200]}"
                keep(push_later(repo, run_id, order_id))
        factory.ledger(run_id, "commit", order_id=order_id, repo=repo_url, commit=sha, problem=repo_problem)

        # ---- deploy + switch, then report ----
        store.update_order(order_id, state="deploying", stage="deploy")
        await asyncio.to_thread(factory.deploy_and_switch, product_id, "1.0.0", work)
        save_meta(product_id, {"repo_name": name, "work": work, "repo_ok": repo is not None, "version": "1.0.0",
                               "who": list(repo.who) if repo else None,
                               "run_id": run_id, "releases": rows, "repo_url": repo_url,
                               "repo_problem": repo_problem})
        notes = (f"Refund desk R1-R12; gate {verdict['passed']} checks passed; issue #{issue}"
                 + (f"; PRODUCT REPO PROBLEM: {repo_problem}" if repo_problem else ""))
        release = {"product_id": product_id, "version": "1.0.0", "repo_url": repo_url, "commit_sha": sha,
                   "notes": notes, **public_endpoints(product_id)}
        answer = await w.call("mark_build_complete", {"order_id": order.get("order_id", order_id), "release": release})
        factory.ledger(run_id, "release", order_id=order_id, version="1.0.0", answer=answer,
                       seconds_total=round(time.time() - t0, 1))
    store.update_order(order_id, state="live", stage="live", note=f"release 1.0.0 reported: {answer}"[:500],
                       release=release)


async def push_later(repo, run_id: str, order_id: str, tries: int = 30) -> None:
    """Keep pushing the product repo every minute (up to 30 min) until GitHub takes it."""
    for _ in range(tries):
        await asyncio.sleep(60)
        try:
            await asyncio.to_thread(repo.push, 1)
            factory.ledger(run_id, "push-later", order_id=order_id, ok=True)
            return
        except Exception as exc:
            log.warning("push later failed: %s", exc)
    factory.ledger(run_id, "push-later", order_id=order_id, ok=False)


def next_version(version: str) -> str:
    major, minor, *_ = (version.split(".") + ["0", "0"])[:3]
    return f"{major}.{int(minor) + 1}.0"


async def apply_change(order_id: str, order: dict, product_id: str, world: dict) -> None:
    """Fast path first, GitHub after: the change must be LIVE quickly (16 Dec: a 20 s GitHub timeout
    made report_change_live arrive after the run ended). The commit is made locally first, so its
    sha is known at once; it is pushed right after the switch, then RELEASES.md records it."""
    run_id = order.get("run_id") or ""
    real_id = order.get("order_id", order_id)
    text = order.get("request_text", "")
    store.update_order(order_id, state="building", stage="change", note=text[:300])
    meta = load_meta(product_id)
    version = next_version(meta["version"])
    work = meta["work"]
    if meta.get("mode") == "agent":
        store.update_order(order_id, state="testing", stage="agents", note="coding agents applying the change")
        res = await agent_build.change(run_id, work, meta.get("spec") or {}, text, meta.get("tools") or {}, version)
        v = res.get("verdict") or {}
        factory.ledger(run_id, "gate", order_id=order_id, version=version, verdict="pass" if res["ok"] else "fail",
                       passed=v.get("passed"), total=v.get("total"), rounds=res["rounds"], evidence=v.get("file"),
                       changed=res.get("changed"), error=res.get("error"))
        if not res["ok"]:
            store.update_order(order_id, state="failed", stage="gate",
                               note=f"change not live, old version stays: {res.get('error') or res.get('changed')}"[:300])
            return  # the old version stays live: the sign never turned
        change = {"edits": res["changed"]}
        verdict = {"verdict": "pass", "passed": v.get("passed"), "total": v.get("total")}
        meta["spec"] = res["spec"]
        label = "Desk"
    else:
        change = factory.parse_change(text)
        factory.ledger(run_id, "change-read", order_id=order_id, edits=change["edits"], unread=change["unread"])
        if not change["edits"]:
            store.update_order(order_id, state="failed", note=f"could not read the change: {change['unread']}")
            return
        factory.change_mold(os.path.join(work, "refund_desk", "mold.json"), version, change["edits"], real_id, text)

        store.update_order(order_id, state="testing", stage="gate")
        verdict = await asyncio.to_thread(factory.gate, work, version, run_id)
        factory.ledger(run_id, "gate", order_id=order_id, version=version, verdict=verdict["verdict"],
                       passed=verdict["passed"], failed=verdict["failed"], evidence=verdict["file"])
        if verdict["verdict"] != "pass":
            store.update_order(order_id, state="failed", stage="gate", note=f"gate failed: {verdict['failing'][:3]}")
            return  # the old version stays live: the sign never turned
        label = "Refund desk"

    # Issue (at most ~15 s; the change does not wait longer for GitHub), then a LOCAL commit naming it.
    repo, repo_problem, issue = None, "", 0
    if meta.get("repo_ok") and meta.get("who"):
        repo = factory.make_repo(meta["repo_name"], run_id)
        repo.who = tuple(meta["who"])
        try:
            issue = await asyncio.wait_for(asyncio.to_thread(
                repo.issue, f"Change order {real_id}: policy {version}",
                f"Run `{run_id}`.\n\nClient text:\n\n> {text}\n\nMold edits: {change['edits']}"), timeout=15)
        except Exception as exc:
            repo_problem = f"issue not created in time: {type(exc).__name__}"
    sha = harness_commit()
    if repo:
        sha = await asyncio.to_thread(repo.commit, f"{label} {version}: change order "
                                      f"(issue #{issue or 'pending'}; run {run_id}; order {real_id})")

    store.update_order(order_id, state="deploying", stage="switch")
    before = await asyncio.to_thread(factory.deploy_and_switch, product_id, version, work)
    factory.ledger(run_id, "switch", order_id=order_id, before=before, after=version, commit=sha)
    async with open_world(world, order_id, "factory") as w:
        extra = {k: v for k, v in public_endpoints(product_id).items() if k == "endpoints"}
        answer = await w.call("report_change_live", {"order_id": real_id, "version": version, "commit_sha": sha, **extra})
    factory.ledger(run_id, "change-live", order_id=order_id, version=version, answer=answer)

    rows = meta["releases"] + [{"version": version, "date": time.strftime("%Y-%m-%d %H:%M", time.gmtime()),
                                "run_id": run_id or "none", "order_id": real_id, "commit": sha,
                                "gate": f"pass {verdict['passed']}/{verdict['total']}",
                                "note": f"change order (issue #{issue or 'pending'}): {', '.join(change['edits'])}"}]
    meta.update(version=version, releases=rows)
    save_meta(product_id, meta)
    store.update_order(order_id, state="live", stage="live", note=f"change {version} live: {answer}"[:500],
                       release={"product_id": product_id, "version": version, "repo_url": meta.get("repo_url"),
                                "commit_sha": sha})
    if repo:  # now the slow part: push the commit, then record it in RELEASES.md
        try:
            await asyncio.to_thread(repo.push)
            with open(os.path.join(work, "RELEASES.md"), "w") as f:
                f.write(factory.releases_text(rows))
            await asyncio.to_thread(repo.commit_and_push,
                                    f"RELEASES.md: {version} is {sha[:7]} (closes #{issue or 'pending'}; run {run_id})")
        except Exception as exc:
            repo_problem += f"; push failed: {str(exc)[:200]}"
    factory.ledger(run_id, "change-pushed", order_id=order_id, commit=sha, problem=repo_problem)


# ====================================================================== new client: coding agents
TEMPLATE_SCENARIOS = ("halden-trail", "factory-contract-check", "contract-check")


def public_endpoints(product_id: str) -> dict:
    """HTTPS mode only: where the world should POST webhooks for this product. Over the relay (no public
    URL set) both are left out, as the guide says. HARNESS_PUBLIC_URL is set by the sandbox entrypoint."""
    base = os.environ.get("HARNESS_PUBLIC_URL", "").rstrip("/")
    if not base.startswith("http"):
        return {}
    return {"webhook_url": f"{base}/hooks/{product_id}", "endpoints": {"health": f"{base}/health"}}


def build_mode(view: dict) -> str:
    """'template' for the refund-desk scenarios we built by hand, 'agent' for any other client.
    HARNESS_BUILD_MODE=agent|template forces one (used to rehearse the agent build on Halden)."""
    forced = os.environ.get("HARNESS_BUILD_MODE", "").lower()
    if forced in ("agent", "template"):
        return forced
    data = view.get("data", view) if isinstance(view, dict) else {}
    scenario = str(((data or {}).get("scenario") or {}).get("id", "")).lower()
    return "template" if any(scenario.startswith(s) for s in TEMPLATE_SCENARIOS) else "agent"


def brief_text(view: dict) -> str:
    data = view.get("data", view) if isinstance(view, dict) else {}
    scenario = (data or {}).get("scenario") or {}
    return str(scenario.get("instruction_md") or scenario.get("brief") or json.dumps(scenario)[:4000])


async def read_policy_pages(w, run_id: str, tools: dict) -> str:
    """Policy pages are written rules; read them all before asking people (the gaps are what we ask)."""
    if "policy_list" not in tools or "policy_read" not in tools:
        return ""
    pages = []
    # Larkspur run 1 (18 Dec): we sent both "page_id" and "id"; the world refused, so no page was read.
    arg = next((a for a in ("page_id", "id", "slug") if a in (tools["policy_read"] or {})), "page_id")
    listing = agent_build.models_safe_unwrap(await w.call("policy_list", {}))
    for item in (listing.get("pages") or listing.get("policies") or listing.get("items") or [])[:10]:
        page_id = item.get("id") or item.get("page_id") or item.get("slug") if isinstance(item, dict) else item
        page = agent_build.models_safe_unwrap(await w.call("policy_read", {arg: page_id}))
        pages.append(f"## {page_id}\n{page.get('text') or page.get('body') or json.dumps(page)[:4000]}")
    factory.ledger(run_id, "policy-pages", pages=len(pages))
    return "\n\n".join(pages)


async def discover_more(w, run_id, product_id, order_id, view, people, budget: int) -> int:
    """Model-written follow-up questions, logged with the unknown each one settles."""
    if budget <= 0:
        return 0
    conversation = factory.conversation_lines(product_id, order_id)
    questions = await agent_build.followup_questions(run_id, brief_text(view), people, conversation, budget)
    asked = 0
    for q in questions:
        try:
            answer = await w.call("ask_person", {"persona_id": q["persona_id"], "question": str(q["question"])[:500]})
        except WorldDown as exc:   # one question without an answer must not end the whole build
            factory.ledger(run_id, "question-failed", persona_id=q["persona_id"], reason=str(exc)[:200])
            continue
        asked += 1
        log_conversation(product_id, order_id, {"at": time.time(), "persona_id": q["persona_id"],
                                                "question": q["question"], "answer": answer,
                                                "why": f"follow-up (model): {q.get('why', '')}"})
    return asked


async def build_with_agents(w, order_id, order, product_id, run_id, view, people, listing, t0) -> None:
    tools, docs = agent_build.service_tools(listing)
    agent_build.TOOL_DOCS.update(docs)
    brief = brief_text(view)
    try:
        brief += "\n\nPOLICY PAGES:\n" + await read_policy_pages(w, run_id, tools)
    except Exception as exc:
        factory.ledger(run_id, "policy-pages-failed", reason=str(exc)[:200])
    conversation = [{**c, "answer": agent_build.answer_text(c.get("answer"))}
                    for c in factory.conversation_lines(product_id, order_id)]

    store.update_order(order_id, state="building", stage="agents", note=f"coding agents building from {len(conversation)} answers")
    name = factory.repo_name(order.get("client_name", ""), run_id)
    repo, repo_problem = await asyncio.to_thread(open_repo, name, run_id, f"Desk for {order.get('client_name', 'client')} (run {run_id})")
    work = repo.dir if repo else os.path.join(factory.WORKDIR, "product-repos", name)
    os.makedirs(work, exist_ok=True)
    try:
        result = await agent_build.build(run_id, work, brief, people, conversation, tools)
    except Exception as exc:
        log.exception("agent build failed")
        result = {"ok": False, "spec": None, "verdict": {"passed": 0, "total": 0}, "rounds": 0, "error": str(exc)[:300]}
    fallback = not result["ok"]
    if fallback:
        agent_build.install_fallback(work, result.get("spec"), tools, "1.0.0")
    factory.ledger(run_id, "agent-build", order_id=order_id, ok=result["ok"], rounds=result["rounds"],
                   passed=result["verdict"].get("passed"), total=result["verdict"].get("total"),
                   fallback=fallback, partial=bool(result.get("partial")), model_usd=models.spent_usd(),
                   error=result.get("error"))
    spec = result.get("spec") or {}
    issue = 0
    if repo:
        issue = await asyncio.to_thread(repo.issue, "Build desk 1.0.0 from the mold", (
            f"Run `{run_id}`, order `{order_id}`.\n\nRules: "
            + "; ".join(f"{r.get('id')}: {r.get('text')}" for r in spec.get("rules", []))[:3000]
            + f"\n\nDefaults to confirm: {spec.get('defaults_to_confirm', [])}"))
    with open(os.path.join(work, "README.md"), "w") as f:
        f.write(f"# {name}\n\nBuilt by the delivery harness (bot) with coding agents during run `{run_id}`.\n"
                "Logic: desk/logic.py (written by the coding agent). Safety frame: desk/frame.py (fixed).\n"
                "Design basis: desk/mold.json (rules, numbers with sources, defaults to confirm).\n"
                + ("\n**Fallback build:** the agent logic did not pass the hidden checks in time; every delivery "
                   "goes to a person and no money moves.\n" if fallback else "")
                + (f"\n**Partial build:** no safety case failed, but only {result['verdict'].get('passed')} of "
                   f"{result['verdict'].get('total')} hidden cases passed (below the 85% gate). Failing cases are "
                   "listed in the ledger (agent-partial).\n" if result.get("partial") else ""))
    gate_text = (f"cases {result['verdict'].get('passed')}/{result['verdict'].get('total')}"
                 + (" (fallback)" if fallback else "") + (" (partial: no safety failure, below 85%)" if result.get("partial") else ""))
    rows = [{"version": "1.0.0", "date": time.strftime("%Y-%m-%d %H:%M", time.gmtime()), "run_id": run_id or "none",
             "order_id": order_id, "gate": gate_text, "note": f"coding-agent build (issue #{issue})"}]
    sha, repo_url = harness_commit(), os.environ.get("HARNESS_REPO_URL", "https://github.com/bisrat-data/trp2-week2-harness")
    if repo:
        sha = await asyncio.to_thread(repo.commit, f"Desk 1.0.0 by coding agents (issue #{issue}; run {run_id}; order {order_id})")
        repo_url = repo.url
        rows[0]["commit"] = sha
        with open(os.path.join(work, "RELEASES.md"), "w") as f:
            f.write(factory.releases_text(rows))
        await asyncio.to_thread(repo.commit, f"RELEASES.md: 1.0.0 is {sha[:7]} (closes #{issue}; run {run_id})")
        try:
            await asyncio.to_thread(repo.push)
        except Exception as exc:
            repo_problem = f"push delayed: {str(exc)[:200]}"
            keep(push_later(repo, run_id, order_id))
    factory.ledger(run_id, "commit", order_id=order_id, repo=repo_url, commit=sha, problem=repo_problem)

    await asyncio.to_thread(factory.deploy_and_switch, product_id, "1.0.0", work)
    save_meta(product_id, {"repo_name": name, "work": work, "repo_ok": repo is not None, "version": "1.0.0",
                           "who": list(repo.who) if repo else None, "run_id": run_id, "releases": rows,
                           "repo_url": repo_url, "repo_problem": repo_problem, "mode": "agent",
                           "spec": spec, "tools": tools})
    release = {"product_id": product_id, "version": "1.0.0", "repo_url": repo_url, "commit_sha": sha,
               "notes": f"coding-agent build; {gate_text}; issue #{issue}", **public_endpoints(product_id)}
    answer = await w.call("mark_build_complete", {"order_id": order.get("order_id", order_id), "release": release})
    factory.ledger(run_id, "release", order_id=order_id, version="1.0.0", answer=answer,
                   seconds_total=round(time.time() - t0, 1))
    store.update_order(order_id, state="live", stage="live", note=f"release 1.0.0 reported: {answer}"[:500], release=release)
