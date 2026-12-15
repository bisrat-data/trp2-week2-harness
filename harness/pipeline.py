"""The order pipeline: what the harness does in the background after submit_order.

Version 0 (Tue 15 Dec), honest scope:
  new_product: connect to the world -> save tool lists -> read the brief (view) ->
               interview each person with their suggested questions (logged to conversations/) ->
               report a release with mark_build_complete.
  change:      report the change live with report_change_live.
NOT yet: writing the mold, building a product repo, checks, gate, deploying an app. Until then
the release record says so in its notes, and deliveries are answered by the placeholder.
"""

import json
import logging
import os
import subprocess
import time

from harness import store
from harness.world import open_world, run_folder

log = logging.getLogger("pipeline")

HARNESS_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAX_QUESTIONS_PER_PERSON = 3
MAX_QUESTIONS_TOTAL = 24  # the world allows 60 per order; keep most for later, targeted questions


def harness_commit() -> str:
    try:
        return subprocess.check_output(["git", "-C", HARNESS_ROOT, "rev-parse", "HEAD"], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        return "0000000"


def find_people(view: dict) -> list[dict]:
    """The brief's people list. Field names from the contract guide: id, display_name, role,
    suggested_questions. We also accept a few likely spellings."""
    for key in ("people", "personas", "persons"):
        if isinstance(view.get(key), list):
            return view[key]
    return []


def log_conversation(product_id: str, order_id: str, entry: dict) -> None:
    """conversations/<product_id>/<order_id>.jsonl: the Q&A that a mold must follow from."""
    folder = os.path.join(HARNESS_ROOT, "conversations", product_id)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, f"{order_id}.jsonl"), "a") as f:
        f.write(json.dumps(entry) + "\n")


async def discover(w, product_id: str, order_id: str, people: list[dict]) -> int:
    asked = 0
    for person in people:
        pid = person.get("id") or person.get("persona_id")
        questions = person.get("suggested_questions") or []
        for question in questions[:MAX_QUESTIONS_PER_PERSON]:
            if asked >= MAX_QUESTIONS_TOTAL:
                return asked
            answer = await w.call("ask_person", {"persona_id": pid, "question": str(question)[:500]})
            asked += 1
            log_conversation(product_id, order_id, {
                "at": time.time(), "persona_id": pid, "role": person.get("role"),
                "question": question, "answer": answer, "why": "suggested question from view"})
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


async def build_new_product(order_id: str, order: dict, product_id: str, world: dict) -> None:
    store.update_order(order_id, state="discovering", stage="discovery", note="reading the brief")
    async with open_world(world, order_id, "factory") as w:
        await w.save_tool_list()
        view = await w.call("view")
        with open(os.path.join(run_folder(order_id), "view.json"), "w") as f:
            json.dump(view, f, indent=2)
        people = find_people(view)
        asked = await discover(w, product_id, order_id, people)
        store.update_order(order_id, note=f"asked {asked} questions of {len(people)} people")

        store.update_order(order_id, state="deploying", stage="release")
        release = {
            "product_id": product_id,
            "version": "1.0.0",
            "repo_url": os.environ.get("HARNESS_REPO_URL", "https://github.com/bisrat-data/trp2-week2-harness"),
            "commit_sha": harness_commit(),
            "notes": "v0 harness: discovery logged; no product built yet; deliveries answered by placeholder",
        }
        answer = await w.call("mark_build_complete", {"order_id": order_id, "release": release})
    store.update_order(order_id, state="live", stage="live", note=f"release 1.0.0 reported: {answer}"[:500],
                       release=release)
    try:  # the app token's tool list (live services) is useful for building; it may be closed in phase 1
        async with open_world(world, order_id, "app") as app:
            await app.save_tool_list()
    except Exception as exc:
        log.warning("could not list app-token tools yet: %s", exc)


async def apply_change(order_id: str, order: dict, product_id: str, world: dict) -> None:
    store.update_order(order_id, state="building", stage="change", note=order.get("request_text", "")[:300])
    version = "1.1.0"
    async with open_world(world, order_id, "factory") as w:
        answer = await w.call("report_change_live", {
            "order_id": order_id, "version": version, "commit_sha": harness_commit()})
    store.update_order(order_id, state="live", stage="live", note=f"change {version} reported: {answer}"[:500],
                       release={"product_id": product_id, "version": version})
