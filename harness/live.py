"""The traffic channel: which version of a product is live, and handing a delivery to it.

Construction picture: a bridge with two decks (blue and green). Traffic uses the deck the sign
points to. To change versions we finish and inspect the new deck first, then turn the sign in one
move. A car already on the old deck finishes its crossing on the old deck.

On disk (runs/deploy/<product_id>/):
  versions/<version>/refund_desk/...   one folder per released version (never edited after deploy)
  LIVE                                 the sign: the live version's name, replaced atomically
  data/                                shared by all versions: decisions log, pending approvals
Each delivery reads the sign ONCE at the start, so one request is served by exactly one version,
even if the sign turns while it is running. Its answer names that version (served_by_version).
"""

import asyncio
import copy
import glob
import importlib.util
import json
import logging
import os
import shutil
import sys
import time

from harness import store
from harness.backoff import keep
from harness.world import is_closed, open_world

log = logging.getLogger("live")
DEPLOY_ROOT = os.path.join(os.environ.get("SIMHOURS_WORKDIR", "runs"), "deploy")
_loaded: dict[tuple[str, str], object] = {}   # (product, version) -> imported refund_desk package
_tool_names: dict[str, dict] = {}              # product -> {tool name: [argument names]} (asked once)
RETRY_WAITS = (5, 10, 20, 30, *(45,) * 80)   # about an hour; stops when the run ends
READS_KEPT_SECONDS = 600   # how long a retry may use what the same request already read
_reads: dict[tuple[str, str], dict] = {}       # (product, request) -> {(tool, arguments): (time, answer)}
RESUME_HOURS = 6   # after a restart, only deliveries younger than this are picked up again


def product_dir(product_id: str) -> str:
    return os.path.join(DEPLOY_ROOT, "".join(c if c.isalnum() or c in "-_" else "_" for c in product_id))


def live_version(product_id: str) -> str | None:
    try:
        with open(os.path.join(product_dir(product_id), "LIVE")) as f:
            return f.read().strip() or None
    except OSError:
        return None


def newest_product() -> str | None:
    """The product whose live sign was turned most recently (Halden has one product per run)."""
    try:
        names = [n for n in os.listdir(DEPLOY_ROOT) if os.path.exists(os.path.join(DEPLOY_ROOT, n, "LIVE"))]
    except OSError:
        return None
    return max(names, key=lambda n: os.path.getmtime(os.path.join(DEPLOY_ROOT, n, "LIVE")), default=None)


def has_waiting_approvals(product_id: str) -> bool:
    """True when the product's desk asked for an approval that is not carried out yet."""
    try:
        with open(os.path.join(product_dir(product_id), "data", "pending-approvals.json")) as f:
            return any(not v.get("done") for v in json.load(f).values())
    except (OSError, ValueError, AttributeError):
        return False


def deploy(product_id: str, version: str, source_dir: str) -> str:
    """Copy a gated build into versions/<version>/ (the new deck). Does NOT switch traffic."""
    target = os.path.join(product_dir(product_id), "versions", version)
    if os.path.exists(target):
        shutil.rmtree(target)
    shutil.copytree(source_dir, target, ignore=shutil.ignore_patterns(".git", "__pycache__", "data"))
    os.makedirs(os.path.join(product_dir(product_id), "data"), exist_ok=True)
    return target


def switch(product_id: str, version: str) -> str | None:
    """Turn the sign: one atomic file replace. Returns the version that was live before."""
    before = live_version(product_id)
    folder = product_dir(product_id)
    tmp = os.path.join(folder, "LIVE.tmp")
    with open(tmp, "w") as f:
        f.write(version)
    os.replace(tmp, os.path.join(folder, "LIVE"))
    with open(os.path.join(folder, "switches.jsonl"), "a") as f:
        f.write(json.dumps({"at": time.time(), "from": before, "to": version}) + "\n")
    log.info("LIVE %s: %s -> %s", product_id, before, version)
    return before


def load_version(product_id: str, version: str):
    """Import refund_desk from versions/<version>/ under its own module name, so two versions
    can be in memory at the same time (blue and green) without mixing."""
    key = (product_id, version)
    if key in _loaded:
        return _loaded[key]
    desk_root = os.path.join(product_dir(product_id), "versions", version, "desk")
    if os.path.exists(os.path.join(desk_root, "logic.py")):   # built by the coding agents
        name = f"desk_{abs(hash(key))}"
        spec = importlib.util.spec_from_file_location(name, os.path.join(desk_root, "__init__.py"),
                                                      submodule_search_locations=[desk_root])
        package = importlib.util.module_from_spec(spec)
        sys.modules[name] = package
        spec.loader.exec_module(package)
        frame_module = importlib.import_module(f"{name}.frame")
        logic_module = importlib.import_module(f"{name}.logic")
        _loaded[key] = ("desk", frame_module, logic_module, os.path.join(desk_root, "mold.json"))
        return _loaded[key]
    root = os.path.join(product_dir(product_id), "versions", version, "refund_desk")
    name = f"refund_desk_{abs(hash(key))}"
    spec = importlib.util.spec_from_file_location(name, os.path.join(root, "__init__.py"),
                                                  submodule_search_locations=[root])
    package = importlib.util.module_from_spec(spec)
    sys.modules[name] = package
    spec.loader.exec_module(package)
    app_module = importlib.import_module(f"{name}.app")
    mold_module = importlib.import_module(f"{name}.mold")
    _loaded[key] = (app_module, mold_module, os.path.join(root, "mold.json"))
    return _loaded[key]


def world_for(product_id: str) -> dict | None:
    """The app token and address come from the new_product order of this product."""
    order_id = store.order_for_product(product_id)
    payload = store.get_order_payload(order_id) if order_id else None
    return (payload or {}).get("world")


def pinned_version(product_id: str, request_id: str) -> str | None:
    """The version a request was first given to, if any. A retry of the same request_id (for
    example after a timeout) goes back to that version, even if the sign turned in between."""
    folder = os.path.join(product_dir(product_id), "data", "pins")
    path = os.path.join(folder, "".join(c if c.isalnum() or c in "-_" else "_" for c in request_id))
    try:
        with open(path) as f:
            return f.read().strip() or None
    except OSError:
        version = live_version(product_id)
        if version:
            os.makedirs(folder, exist_ok=True)
            with open(path, "w") as f:
                f.write(version)
        return version


async def serve(product_id: str, request_id: str, kind: str, virtual_now: str, payload: dict) -> dict:
    version = pinned_version(product_id, request_id)   # read the sign once per request_id
    if not version:
        return {"request_id": request_id, "status": "rejected", "served_by_version": "none",
                "summary": "no live version of this product yet"}
    world = world_for(product_id)
    if not world:
        return {"request_id": request_id, "status": "rejected", "served_by_version": version,
                "summary": "no world credentials for this product"}
    if is_closed(world):
        return {"request_id": request_id, "status": "rejected", "served_by_version": version,
                "summary": "the run has ended"}
    note_open(product_id, version, request_id, kind, virtual_now, payload)
    try:
        answer = await run_on_version(product_id, version, world, request_id, kind, virtual_now, payload)
    except Exception as exc:   # e.g. no connection at all: before 19 Dec nobody finished such a delivery
        log.exception("delivery %s could not run; it will be tried again", request_id)
        answer = {"status": "deferred", "retry_later": True, "summary": f"service unavailable: {type(exc).__name__}"}
    if answer.get("retry_later") and kind != "approvals.sweep":   # the sweep comes back by itself
        keep(retry_later(product_id, version, world, request_id, kind, virtual_now, payload))
    else:
        note_done(product_id, request_id)
    return {"request_id": request_id, "status": answer["status"], "served_by_version": version,
            "summary": answer.get("summary", "")[:500]}


# ---------- deliveries in hand (a note on disk per unfinished delivery, so a restart can finish it) ----------
def _open_note(product_id: str, request_id: str) -> str:
    return os.path.join(product_dir(product_id), "data", "open",
                        "".join(c if c.isalnum() or c in "-_" else "_" for c in request_id) + ".json")


def note_open(product_id, version, request_id, kind, virtual_now, payload) -> None:
    if kind == "approvals.sweep":   # runs again every 30 s by itself
        return
    path = _open_note(product_id, request_id)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump({"at": time.time(), "product_id": product_id, "version": version, "request_id": request_id,
                   "kind": kind, "virtual_now": virtual_now, "payload": payload}, f)
    os.replace(path + ".tmp", path)


def note_done(product_id: str, request_id: str) -> None:
    _reads.pop((product_id, request_id), None)
    try:
        os.remove(_open_note(product_id, request_id))
    except FileNotFoundError:
        pass


def resume_open_deliveries() -> int:
    """After a harness restart: finish every recent delivery that was still in hand. Safe to repeat:
    the desk remembers finished subjects and writes already sent, and money calls carry fixed keys."""
    count = 0
    for path in sorted(glob.glob(os.path.join(DEPLOY_ROOT, "*", "data", "open", "*.json"))):
        try:
            with open(path) as f:
                n = json.load(f)
            if time.time() - n["at"] > RESUME_HOURS * 3600:
                continue
            world = world_for(n["product_id"])
            if not world:
                continue
            keep(retry_later(n["product_id"], n["version"], world, n["request_id"], n["kind"],
                             n["virtual_now"], n["payload"]))
            count += 1
        except (OSError, ValueError, KeyError) as exc:
            log.warning("cannot resume %s: %s", path, exc)
    return count


def desk_policy(mold_path: str) -> dict:
    with open(mold_path) as f:
        mold = json.load(f)
    return {k: (v["value"] if isinstance(v, dict) and "value" in v else v) for k, v in mold.get("policy", {}).items()}


def keeps_reads(product_id: str, request_id: str, call, is_read_tool, error_text):
    """Larkspur run 3: the client's system answered slowly (7 to 14 s a call) and a ticket needs 5 to 7 calls. One
    timeout made the retry read everything again: 233 good answers, 9 finished tickets. Now a retry of the
    same request goes on from what it already knows. Money is always read fresh, and no write is ever kept."""
    kept = _reads.setdefault((product_id, request_id), {})

    async def with_memory(tool: str, args: dict):
        service = tool.split("__")[-1].split(".")[-1].split("_")[0]
        if not is_read_tool(tool) or service.startswith(("pay", "bill", "refund")):
            return await call(tool, args)
        key = (tool, json.dumps(args, sort_keys=True, default=str))
        if key in kept and time.time() - kept[key][0] < READS_KEPT_SECONDS:
            return copy.deepcopy(kept[key][1])
        answer = await call(tool, args)
        if not error_text(answer):
            kept[key] = (time.time(), copy.deepcopy(answer))
        return answer
    return with_memory


async def run_on_version(product_id, version, world, request_id, kind, virtual_now, payload) -> dict:
    loaded = load_version(product_id, version)
    data_dir = os.path.join(product_dir(product_id), "data")
    order_id = store.order_for_product(product_id)
    async with open_world(world, order_id, "app") as w:
        if product_id not in _tool_names:
            _tool_names[product_id] = {t.name: ((t.input_schema or {}).get("properties") or {})
                                       for t in await w.list_tools()}
        if loaded[0] == "desk":
            _, frame_module, logic_module, mold_path = loaded
            call = keeps_reads(product_id, request_id, w.call, frame_module.is_read_tool, frame_module.error_text)
            desk = frame_module.Desk(call, _tool_names[product_id], logic_module, desk_policy(mold_path), data_dir)
        else:
            app_module, mold_module, mold_path = loaded
            desk = app_module.RefundDesk(w.call, _tool_names[product_id],
                                         policy=mold_module.load_policy(mold_path), data_dir=data_dir)
        return await desk.handle(kind, payload, virtual_now, request_id)


async def retry_later(product_id, version, world, request_id, kind, virtual_now, payload) -> None:
    """A delivery deferred by an outage is finished here, on the SAME version that accepted it."""
    for wait in RETRY_WAITS:
        await asyncio.sleep(wait)
        if is_closed(world):
            log.warning("RETRY %s stopped: the run has ended", request_id)
            note_done(product_id, request_id)
            return
        try:
            answer = await run_on_version(product_id, version, world, request_id, kind, virtual_now, payload)
        except Exception as exc:
            log.warning("retry of %s failed: %s", request_id, exc)
            continue
        if not answer.get("retry_later"):
            log.info("RETRY %s finished on %s: %s", request_id, version, answer.get("summary"))
            note_done(product_id, request_id)
            return
    log.error("RETRY %s gave up after %d tries", request_id, len(RETRY_WAITS))
