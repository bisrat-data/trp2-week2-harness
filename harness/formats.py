"""What a client's records look like: field names and formats only, learned from our own earlier live runs.

Larkspur run 2 (19 Dec): the tool list says WHICH tools exist, not what their answers look like. The inspector
guessed ("items", price 1250), the builder followed the guess, 24 of 25 hidden cases passed, and the live
product could not read one real order ("lines", price "12.50").

PRIVACY: this repo is public. A value is never stored, only its format ("decimal text like 0.00"). Field names
are stored only if they look like field names; anything else (an id used as a key) becomes "<name>".
    python -m harness.formats        # learn from the run files on this laptop, write knowledge/formats/*.json
"""
import glob
import hashlib
import json
import logging
import os
import re

from harness import factory

log = logging.getLogger("formats")
FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "knowledge", "formats")
READ_VERBS = {"get", "list", "find", "search", "read", "view", "query", "lookup", "fetch", "check"}
PATTERNS = [(r"", "empty text"), (r"-?\d+\.\d{1,2}", "decimal text like 0.00"), (r"\d+", "digits as text"),
            (r"\d{4}-\d\d-\d\d", "date text YYYY-MM-DD"), (r"\d{4}-\d\d-\d\dT\d\d:\d\d", "local time text YYYY-MM-DDTHH:MM"),
            (r"\d{4}-\d\d-\d\dT[\d:.]+(Z|[+-]\d\d:\d\d)", "time text with zone YYYY-MM-DDTHH:MM:SSZ"),
            (r"\d{4}-\d\d-\d\dT[\d:.]+", "local time text YYYY-MM-DDTHH:MM:SS"), (r"\d{4}-W\d\d", "week text YYYY-Www"),
            (r"(mon|tue|wed|thu|fri|sat|sun) \d\d:\d\d", "weekday and time text like ddd HH:MM (lower case)"),
            (r"(Africa|America|Asia|Atlantic|Australia|Europe|Pacific)/\w+", "time zone name like Area/City"),
            (r"\S*\d\S*", "id text"), (r"\S+", "one word"), (r"(?s).*", "words")]
LOOSE = {"empty text", "id text", "one word", "words", "digits as text", "time zone name like Area/City"}
SOMETIMES = " (sometimes missing)"


def leaf(value) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true or false"
    if isinstance(value, int):
        return "whole number"
    if isinstance(value, float):
        return "decimal number"
    return next(name for pattern, name in PATTERNS if re.fullmatch(pattern, str(value)))


def field(name) -> str:
    return name if re.fullmatch(r"[a-z][a-z_]{0,39}", str(name)) else "<name>"


def add(node: dict, value) -> dict:
    """Put one observed value into the description. {"dicts": n, "fields": {name: {"n", "node"}}, "each", "leaf"}"""
    if isinstance(value, dict):
        node["dicts"] = node.get("dicts", 0) + 1
        for name in {field(k) for k in value}:
            entry = node.setdefault("fields", {}).setdefault(name, {"n": 0, "node": {}})
            entry["n"] += 1
            for k, v in value.items():
                if field(k) == name:
                    add(entry["node"], v)
    elif isinstance(value, list):
        each = node.setdefault("each", {})
        for v in value:
            add(each, v)
    else:
        node["leaf"] = sorted(set(node.get("leaf", [])) | {leaf(value)})
    return node


def show(node: dict):
    """The description as the models read it."""
    out = []
    if node.get("dicts"):
        out.append({k + ("" if e["n"] == node["dicts"] else SOMETIMES): show(e["node"])
                    for k, e in sorted(node.get("fields", {}).items())})
    if "each" in node:
        out.append([show(node["each"])] if node["each"] else [])
    if node.get("leaf"):
        out.append(" or ".join(node["leaf"]))
    return out[0] if len(out) == 1 else {"one of": out} if out else "never seen"


def differences(value, node: dict, path: str) -> list[str]:
    """Where an invented answer could not come from the real world."""
    if isinstance(value, dict):
        if not node.get("dicts"):
            return [f"{path} is an object, really: {json.dumps(show(node))[:120]}"]
        fields, out = node.get("fields", {}), []
        for k, v in value.items():
            name = field(k) if field(k) in fields or "<name>" not in fields else "<name>"
            out += differences(v, fields[name]["node"], f"{path}.{k}") if name in fields else [f"{path}.{k} does not exist"]
        have = {field(k) for k in value}
        return out + [f"{path}.{k} is always there, but missing here" for k, e in fields.items()
                      if e["n"] == node["dicts"] and k not in have and k != "<name>"]
    if isinstance(value, list):
        if "each" not in node:
            return [f"{path} is a list, really: {json.dumps(show(node))[:120]}"]
        return [d for v in value for d in differences(v, node["each"], f"{path}[]")] if node["each"] else []
    kind, real = leaf(value), set(node.get("leaf", []))
    if kind in real or (kind in LOOSE and real & LOOSE):
        return []
    return [f"{path} is {kind}, really: {json.dumps(show(node))[:120]}"]


def _signature(tools) -> str:
    return hashlib.sha256("\n".join(sorted(tools)).encode()).hexdigest()[:10]


def _lines(path: str):
    try:
        with open(path) as f:
            for line in f:
                try:
                    yield json.loads(line)
                except ValueError:
                    continue
    except OSError:
        return


def learn() -> dict:
    """Read the run files on this laptop. Contract checks (check-...) are skipped: their data is made up."""
    from harness.agent_build import service_tools
    found: dict = {}
    for folder in sorted(glob.glob(os.path.join(factory.WORKDIR, "orders-work", "*_*"))):
        order, _, run = os.path.basename(folder).rpartition("_")
        try:
            tools, _ = service_tools(json.load(open(os.path.join(folder, "tools-factory.json"))))
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if order.startswith("check-") or not tools:
            continue
        world = found.setdefault(_signature(tools), {"tools": sorted(tools), "reads": {}, "payloads": {}})
        for x in _lines(os.path.join(folder, "world-calls.jsonl")):
            data = (x.get("result") or {}).get("data") if isinstance(x.get("result"), dict) else None
            tool = str(x.get("tool"))
            if (x.get("role") != "app" or tool not in tools or tool.split("_")[1:2] == [] or tool.split("_")[1] not in READ_VERBS
                    or not isinstance(data, dict) or data.get("status", "ok") != "ok" or x["result"].get("error")):
                continue
            answer = data.get("response", data)
            if isinstance(answer, dict) and answer and not answer.get("error"):
                add(world["reads"].setdefault(tool, {}), answer)
        for x in _lines(os.path.join(factory.WORKDIR, "deploy", f"prod-{order}-{run[:8]}", "data", "decisions.jsonl")):
            if isinstance(x.get("payload"), dict) and re.fullmatch(r"[a-z_.]{1,60}", str(x.get("kind"))):
                add(world["payloads"].setdefault(x["kind"], {}), x["payload"])
    return {k: v for k, v in found.items() if v["reads"]}


def save(found: dict) -> list[str]:
    os.makedirs(FOLDER, exist_ok=True)
    out = []
    for sig, world in found.items():
        path = os.path.join(FOLDER, f"{sig}.json")
        with open(path + ".tmp", "w") as f:
            json.dump(world, f, indent=1, sort_keys=True)
        os.replace(path + ".tmp", path)
        out.append(path)
    return out


def known(tools) -> dict:
    """{"reads", "payloads"} for the world with exactly these tools, or {} (a client we have never served)."""
    sig = _signature(tools)
    try:
        world = learn().get(sig)   # run files first: during a change order they hold this very run
        if world:
            if not os.environ.get("HARNESS_LOCAL_TEST_WORLD"):   # the practice world is not a client
                save({sig: world})
            return world
    except Exception as exc:
        log.warning("formats not learned: %s", exc)
    try:
        return json.load(open(os.path.join(FOLDER, f"{sig}.json")))
    except (OSError, ValueError):
        return {}


def text(world: dict, tools=()) -> str:
    """The part of a prompt that tells a model what the real records look like."""
    if not world:
        return ""
    from_tools = [t for t in tools if t.split("_")[1:2] and t.split("_")[1] in READ_VERBS and t not in world["reads"]]
    return ("REAL FORMATS (seen in this client's live system; values hidden). Field names and formats are exactly these:\n"
            + json.dumps({"delivery payload": {k: show(v) for k, v in world["payloads"].items()},
                          "read answers": {k: show(v) for k, v in world["reads"].items()}}, indent=1)
            + (f"\nNever seen yet (formats unknown, be tolerant): {', '.join(from_tools)}" if from_tools else ""))


def case_problems(cases: list, world: dict) -> list[str]:
    """Hidden cases whose payload or read answers could not exist in the real system."""
    out = []
    for c in cases if world else []:
        found = []
        if c.get("kind") in world["payloads"]:
            found += differences(c.get("payload") or {}, world["payloads"][c["kind"]], "payload")
        for tool, answer in (c.get("reads") or {}).items():
            if tool not in world["reads"]:
                continue
            many = answer["by_args"] if isinstance(answer, dict) and isinstance(answer.get("by_args"), dict) else {"": answer}
            for one in many.values():
                if isinstance(one, dict) and (not one or one.get("error")):
                    continue   # "not found" is a fair answer
                found += differences(one, world["reads"][tool], tool)
        out += [f"{c.get('name')}: {d}" for d in dict.fromkeys(found)]
    return out


if __name__ == "__main__":
    for p in save(learn()):
        print(p)
