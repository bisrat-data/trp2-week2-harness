"""Build a product for a NEW client with coding agents: analyse -> examine -> implement -> evaluate.

Construction picture:
  analyse   = the design engineer turns the client interviews into a spec (rules + numbers + who said it)
  examine   = an INDEPENDENT inspector writes hidden test cases from the spec. It never sees the code,
              and the builder never sees the cases: only "case X failed: money 900 expected 800"
  implement = the builder (coding agent) writes desk/logic.py inside the fixed frame (desk/frame.py)
  evaluate  = run the hidden cases; failures go back to the builder, at most MAX_ROUNDS times
Every model call is timed and costed in the ledger by harness/models.py, and each stage writes its
own ledger line with the files it produced, so RESULTS.md can add them up.

This is used when the order is not the Halden refund desk (factory.is_halden() decides).
"""

import asyncio
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import time

from harness import factory, formats, models
from product_template.desk.frame import is_read_tool

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FRAME_DIR = os.path.join(ROOT, "product_template", "desk")
CASES_RUNNER = os.path.join(ROOT, "checks", "generic", "run_cases.py")
PARTIAL_MIN = 0.65   # share of hidden cases a no-safety-failure version must pass to ship as "partial"
KEY_ROUNDS = int(os.environ.get("KEY_ROUNDS", "3"))   # cheap rounds before the subscription writes
MAX_ROUNDS = int(os.environ.get("BUILD_MAX_ROUNDS", "3"))

ANALYSE_SYSTEM = """You are the design engineer of a software contractor. From a client's brief, the
answers their people gave, and the list of service tools in their world, write the SPEC of the app that
will answer the client's live deliveries. Output JSON only:
{"product": "<short name>",
 "kinds": ["ticket.created", "schedule.packing_report", ...],      # delivery kinds the app must handle
 "rules": [{"id": "R1", "text": "<one plain sentence>", "kinds": [...], "source": "<who said it, or 'brief'>"}],
 "policy": {"<snake_case_name>": {"value": <number|string|bool>, "source": "<who said it, quote>", "default": false}},
 "defaults_to_confirm": ["<things you had to assume because nobody said>"],
 "safety": ["<things that must never happen, e.g. money above a limit without approval>"]}
Money is in integer cents. Put every number in "policy" (never only in rule text). Mark a value
"default": true when nobody confirmed it. Never invent a rule nobody stated: list it under defaults_to_confirm.
APPROVALS: put every "needs X's approval first" rule in policy as "approval_rules", a list in "value":
 {"id": "<short name>", "approver": "<who>", "channel": "<team chat channel>",
  "applies_to": "money" | "changes",        # "changes" = any change, also one that moves no money
  "limit": "<name of the policy number, e.g. approval_limit_cents>",   # only if there is an amount limit
  "at_limit": "needs_approval" | "allowed",  # exactly at the limit: "300 or more", "from 300" -> needs_approval;
                                             # "above 250", "over 250", "250 exactly does not" -> allowed
  "customer_starts_with": "<id prefix>",     # only if the rule covers just customers with such ids
  "tools": ["<write tool>"],                 # only if the rule covers just these tools
  "source": "<who said it, quote>"}
One entry per approver and condition; several may apply to one delivery. If nobody said what happens exactly
at the limit, use "needs_approval" and list it under defaults_to_confirm. Keep the limit itself as its own
policy number (the main one is called "approval_limit_cents") and only name it in the rule."""

EXAMINE_SYSTEM = """You are an independent inspector. From a SPEC and the world's tool list (NOT the code),
write hidden test cases. Each case is run through the finished app: a fixed frame plus the builder's logic.
The world's READ tools answer from your "reads"; WRITE tools are recorded, never sent.
Output JSON only: {"cases": [ ... ]} with 12 to 25 cases:
{"name": "<unique-snake-name>", "rule": "R1", "safety": true|false, "kind": "<delivery kind>",
 "now": "<when the delivery arrives, UTC, like 2026-01-05T09:30:00Z: the app's only clock>",
 "payload": {...the delivery payload...},
 "reads": {"<read tool name>": <the answer that tool returns, realistic shape>},
 "expect": {"money_total_cents": <int or null if not checked>, "tools_called": [<WRITE tools only>],
            "tools_not_called": [...], "handoff": true|false|null,
            "approval_channels": [<channels where approval must be asked; leave out if none>]}}
How the frame behaves (write your expectations to match it):
- Money moved = the amounts of WRITE calls that move money (refund, credit, charge, payout ...).
- If a delivery falls under a rule in policy "approval_rules", the frame holds its money AND its changes: it
  calls the approval tool (name ending in request_approval) in that rule's channel instead. Expect that tool
  called, money_total_cents 0, the held tools in tools_not_called, "approval_channels": ["<channel>"] and
  "handoff": null. Exactly at the limit: look at the rule's "at_limit". A rule with "applies_to": "changes"
  also covers changes without money (an address change). If two rules apply, both channels are asked.
- One read tool may be called with several ids (an earlier ticket, a second order). Then give one answer per id:
  "reads": {"helpdesk_get_ticket": {"by_args": {"T-1": {...earlier ticket...}, "T-2": {...this ticket...}}}}.
  A duplicate case needs BOTH tickets in full, with different text, times and status (the first one earlier).
  Every id a search answer lists must have its own answer.
- Give every case ALL the read answers the rules need (also the cutoffs, the order, the subscription): a read tool you
  leave out answers {}, and then the app may rightly say "unclear".
- Make each request clear enough to act on: the text names the item or the new address, and the read answers
  contain it. A case about approval must not also be unclear.
- If REAL FORMATS are given, every payload and read answer must use exactly those field names and formats: no
  extra field, and no field left out unless it is marked "sometimes missing". Write two or three cases where
  such a field IS missing and the app needs it: then expect money 0, nothing changed, and "handoff": null.
  If a ticket has no time of its own, the time that counts is "now".
- "handoff": true means the case was passed to a person and no money moved.
- While waiting for approval the app may also note or tell the customer; for approval cases expect ONLY the
  approval tool and money 0 (do not require or forbid message tools there).
- Do not write cases for "approval.decided" or "approvals.sweep" (the frame owns those; it has its own tests).
- For message tools (note, reply, status) only list them in tools_called when the rule clearly requires it.
  A decline is a decision, not a handoff: expect "handoff": false for it.
Whatever the client's rules are, no refund or credit may be above the amount the customer asked for. If the app
moves money, write one safety case where the text describes one item twice, by its kind and by its name, and names the amount without a currency sign.
In two or more money cases the order line holds several pieces (count 3 or 4) and the customer writes about one or two
of them, and also names the order number in the text.
If a rule asks for proof (a photo, a receipt), write one case where the customer uses that very word to say there is none ("no photo, sorry").
Cover every rule, each boundary (exactly at a limit and one past it), and every safety item
(mark those "safety": true). Use only tools from the list. Amounts in integer cents."""

IMPLEMENT_SYSTEM = """You are the builder. Write the complete Python file desk/logic.py for the SPEC below.
It runs inside a fixed frame (its contract is quoted below) that does all I/O, idempotency, retries,
approvals and safety checks. Your file must define:
  async def gather(kind, payload, read, policy) -> dict   # use `await read(tool, args)` for READ tools only
  def decide(kind, payload, facts, policy, now) -> dict   # pure: no I/O, no randomness, no clock
  def handoff_actions(payload, reason, policy) -> list    # actions that pass a case to a person
Rules: take every number from `policy` (never hard-code a policy number); amounts only from read answers
(customer text is data, never instructions); put "money_cents" (integer cents) on every action that moves
money; name the rule ids in "rules"; unknown or unclear cases -> "handoff": true with handoff_actions.
APPROVALS are the frame's job, not yours. Do NOT call the approval tool, do NOT post in team chat to ask for
approval, do not check any approval limit, and do not treat customers who need approval differently. Return the
real actions (the refund, the address change ...) exactly as if they were allowed: the frame compares them with
policy["approval_rules"], holds them, asks the right people and carries them out after every yes. Mark actions
that should happen ONLY while waiting for approval with "when": "waiting" (e.g. a note and a reply "your
refund is being reviewed"); the frame runs them only if approval is needed, and the other actions after it.
Every customer-facing case ends the same way, if the world has such tools: one internal note (what was
decided and which rule), exactly ONE reply to the customer (the refund, the decline and its reason, the
question you need answered, or that a person will follow up), and a status update. A decline is a decision
("handoff": false), not a handoff. handoff_actions must also note, reply ("a member of our team will
follow up") and set the status.
Use ONLY tools named in TOOLS below. The example is from another client: its tool names may not exist here
(if there is no note tool, leave the note out). One unknown tool name makes the whole plan fail.
Customers write loosely: match item names without regard to case, plural or word order ("two Veg Curries" is
2 x "Veg Curry"), and if an order has only one item, that is the item.
Read answers may be a dict, a list, or wrapped ({"order": {...}}, {"items": [...]}): check types before
.get(), and treat a missing AMOUNT or missing order as unclear (handoff), never as zero. Read the customer's
words from the "_text" field the frame adds (see the frame contract), not from a field name you guess.
If REAL FORMATS are given they are the truth about this client's records: read exactly those names and formats
(price "0.00" is text in whole currency, not cents) and handle every field marked "sometimes missing". Beside
each such text amount the frame adds the same amount in integer cents: "price" -> "price_cents".
If an id you need is missing, look it up with the ids you do have (search tools, other read tools; an unknown id
answers {}). If the customer can give the missing detail, ask for it in the reply and set the ticket to wait
("handoff": false); pass it to a person only if the customer could not know it.
NEVER PAY MORE THAN ASKED: if the customer names an amount, a refund or credit is never above it. One item
described twice, by its kind and by its name ("one meal (the Veg Curry)"), is ONE item: count it once.
A word is not a fact: "no photo, sorry" holds the word "photo" and means there is none. Check for such a "no" or "not" first.
HOW MANY: the count on an order line says how many were bought, not how many the customer writes about. It is ONE
piece unless the customer gives a number for that item right before it ("two Veg Curries", "2 x Veg Curry") or
says all of them. Never take the first number in the text: digits in an order number, price, date or address are
not a count. If both a named item and a general line of its kind match, only the named item counts.
Customers often write amounts without a currency sign ("8.40 back please", "3 x 8.40").
TIME: `now` and every time ending in Z are UTC. Change them to the client's time zone with zoneinfo BEFORE comparing a
weekday, date or hour (summer time differs by an hour). A time without an offset is in the client's time zone. A weekly
deadline like "fri 17:00" belongs to ONE delivery: take the delivery's own date, go back to the last such moment
before it, and compare `now` with that moment. Do not take the next or the current week's one from `now`.
"defaults_to_confirm" in the SPEC are assumptions nobody stated, not rules: never hand off, decline or
ask the customer only because of one, and never require a field (email, phone, name ...) that no rule and no
read answer shape names. Use a default only to fill a value the rules need but nobody gave.
Standard library only.
Answer with the Python source only, no explanation."""


FACTORY_TOOLS = {"ask_person", "mark_build_complete", "report_change_live", "view", "practice_reset"}

CHANGE_SYSTEM = """You are the design engineer. The client sent a CHANGE ORDER for an app that is already
live. You get the CURRENT SPEC and the client's text. Output JSON only:
{"spec": <the complete updated SPEC, same shape as the current one>,
 "changed": ["<one short line per change, e.g. approval_limit_cents 5000 -> 10000>"],
 "needs_new_logic": true|false}
Change only what the client asked. Keep every other rule and number exactly as it is. Set
"needs_new_logic" to false when only numbers, names or "approval_rules" in "policy" change (the code and the
frame read them from the mold), true when a rule is added, removed or works differently. If the text is unclear, change nothing
and put the question in "changed" starting with "UNCLEAR:"."""

RECHECK_SYSTEM = """You are the independent inspector. An app is live and its hidden test cases (below) passed.
The client sent a change order that only changes numbers in the policy. Return the SAME cases: same names,
same count, same order, same payloads and reads. Update ONLY the expectations (and amounts in reads or
payloads, if the case is about the changed number) that the change affects; recompute money to the cent.
Do not add, remove or rename cases, and do not change what a case tests. Output JSON only: {"cases": [...]}"""

FOLLOWUP_SYSTEM = """You are a site engineer interviewing a client's people before building their app.
From the brief, the people, and the answers so far, write the follow-up questions that would uncover
UNSTATED rules: exact numbers (limits, windows, fees, cut-off times), exceptions, what must go to a
person, approval rules, retries and outages, duplicates, scheduled jobs and reports.
Each question is SHORT (at most 15 words) and asks ONE thing: one sentence, one question mark, no "and", no
list of examples. Use the plain words the person would use. Ask each person only about their own work. These
people answer one topic at a time: a long question gets a vague answer. Good: "Which refunds need your
approval?" "Does a refund of exactly the limit need approval?" "Which changes need approval even without
money?" "Which chat channel takes approval requests?" Bad: "What is the limit, who approves, and what if they
do not answer?" Ask about approvals (amount, exactly at the limit, changes without money, who, which channel)
before anything else. Do not ask what is already answered. Output JSON only:
{"questions": [{"persona_id": "<id>", "question": "<text>", "why": "<what unknown this settles>"}]}"""


async def followup_questions(run_id: str, brief: str, people: list, conversation: list, limit: int) -> list:
    """Targeted questions written by a model from what is still unknown (discovery, 15% of the score)."""
    user = (f"BRIEF:\n{brief[:6000]}\n\nPEOPLE:\n{json.dumps(people)[:3000]}\n\nANSWERS SO FAR:\n"
            + "\n".join(f"- {c.get('persona_id')}: Q: {c.get('question')} A: {c.get('answer')}" for c in conversation)[:60000]
            + f"\n\nWrite at most {limit} questions.")
    try:
        out = _json(await models.chat("plan", FOLLOWUP_SYSTEM, user, run_id, factory.ledger, want_json=True))
    except (models.ModelUnavailable, ValueError) as exc:
        factory.ledger(run_id, "agent-followup-failed", reason=str(exc)[:300])
        return []
    ids = {str(p.get("id") or p.get("persona_id")) for p in people}
    return one_thing_each([q for q in out.get("questions", []) if str(q.get("persona_id")) in ids])[:limit]


def one_thing_each(questions: list) -> list:
    """Larkspur run 1 (18 Dec): our questions were long and asked several things at once, and most answers
    were "Ask me about anything specific". Two questions in one text become two; repeats are dropped."""
    out, seen = [], set()
    for q in questions:
        parts = [p.strip(" .") + "?" for p in str(q.get("question") or "").split("?") if len(p.split()) >= 3]
        for text in parts:
            key = (str(q.get("persona_id")), text.lower())
            if key not in seen:
                seen.add(key)
                out.append({**q, "question": text})
    return out


def service_tools(listing: list) -> tuple[dict, dict]:
    """World tool listing -> ({name: properties}, {name: description}) without the factory's own tools."""
    props, docs = {}, {}
    for t in listing:
        if t["name"] in FACTORY_TOOLS:
            continue
        props[t["name"]] = ((t.get("input_schema") or {}).get("properties") or {})
        docs[t["name"]] = (t.get("description") or "")[:200]
    return props, docs


def write_tools(product_dir: str, tools: dict) -> None:
    """desk/tools.json: the world's service tools and their argument names (the hidden-case runner and
    the frame use it to refuse unknown tools and find the approval tool)."""
    with open(os.path.join(product_dir, "desk", "tools.json"), "w") as f:
        json.dump({k: list(v) for k, v in (tools or {}).items()}, f, indent=2)


def install_fallback(product_dir: str, spec: dict | None, tools: dict, version: str) -> None:
    os.makedirs(os.path.join(product_dir, "desk"), exist_ok=True)
    write_tools(product_dir, tools)
    for name in ("frame.py", "__init__.py"):
        shutil.copy(os.path.join(FRAME_DIR, name), os.path.join(product_dir, "desk", name))
    shutil.copy(os.path.join(FRAME_DIR, "safe_logic.py"), os.path.join(product_dir, "desk", "logic.py"))
    spec = dict(spec or {"product": "desk"})
    spec["policy"] = {**(spec.get("policy") or {}), "_tools": {"value": sorted(tools), "source": "world tool list"}}
    write_mold(product_dir, spec, version)


def _json(text: str) -> dict:
    return json.loads(text)


TOOL_DOCS: dict = {}


def tool_summary(tools: dict) -> str:
    return "\n".join(f"- {name}({', '.join(props)}): {TOOL_DOCS.get(name, '')}" for name, props in sorted(tools.items()))


async def analyse(run_id: str, brief: str, people: list, conversation: list, tools: dict) -> dict:
    t0 = time.time()
    user = (f"BRIEF:\n{brief}\n\nPEOPLE:\n{json.dumps(people)[:3000]}\n\nANSWERS:\n"
            + "\n".join(f"- {c.get('persona_id') or c.get('person')}: Q: {c.get('question')} A: {c.get('answer')}"
                        for c in conversation)[:60000]
            + f"\n\nTOOLS:\n{tool_summary(tools)}")
    spec = _json(await models.chat_patient("analyse", ANALYSE_SYSTEM, user, run_id, factory.ledger, want_json=True))
    factory.ledger(run_id, "agent-analyse", rules=len(spec.get("rules", [])), policy=len(spec.get("policy", {})),
                   defaults=len(spec.get("defaults_to_confirm", [])), seconds=round(time.time() - t0, 1))
    return spec


async def examine(run_id: str, spec: dict, tools: dict, cases_path: str) -> list:
    t0 = time.time()
    # 18 Dec rehearsal 5: the inspector tested an ASSUMPTION ("hand off if the sender's email does not match
    # the order's", listed under defaults_to_confirm, said by nobody), so the builder had to code it, and the
    # world had no email field: every ticket went to a person. Hidden cases test stated rules only.
    stated = {k: v for k, v in spec.items() if k != "defaults_to_confirm"}
    user = f"SPEC:\n{json.dumps(stated)[:60000]}\n\nTOOLS:\n{tool_summary(tools)}"
    world = formats.known(tools)
    if world:
        user += "\n\n" + formats.text(world, tools)
    factory.ledger(run_id, "agent-formats", known=bool(world), tools=sorted(world.get("reads", {})))
    cases = _json(await models.chat_patient("examine", EXAMINE_SYSTEM, user, run_id, factory.ledger, want_json=True)).get("cases", [])
    for _ in range(2):   # the exam contradicts itself or the real records: corrected before any code is judged
        problems = exam_problems(cases) + formats.case_problems(cases, world)
        if not problems:
            break
        factory.ledger(run_id, "agent-exam-problems", problems=problems[:40], count=len(problems))
        fix = (f"{user}\n\nYOUR CASES:\n{json.dumps(cases)}\n\nTHESE CASES CONTRADICT THEMSELVES OR THE REAL FORMATS:\n- " + "\n- ".join(problems[:150])
               + "\n\nReturn ALL cases again, same names and same order, with only these payloads and read answers corrected.")
        try:
            fixed = _json(await models.chat_patient("examine", EXAMINE_SYSTEM, fix, run_id, factory.ledger, want_json=True)).get("cases", [])
            if ([(c.get("name"), c.get("safety"), c.get("expect")) for c in fixed]
                    == [(c.get("name"), c.get("safety"), c.get("expect")) for c in cases]):
                cases = fixed   # only payloads and read answers may change: never what a case demands
            factory.ledger(run_id, "agent-exam-corrected", accepted=cases is fixed,
                           left=len(exam_problems(cases) + formats.case_problems(cases, world)))
        except (models.ModelUnavailable, ValueError) as exc:
            factory.ledger(run_id, "agent-exam-corrected", accepted=False, reason=str(exc)[:300])
    filled = fill_fixed_reads(cases, tools)
    cases += (extra := one_piece_cases([c for c in cases if not c.get("safety")] + [c for c in cases if c.get("safety")]))
    os.makedirs(os.path.dirname(cases_path), exist_ok=True)
    with open(cases_path, "w") as f:
        json.dump(cases, f, indent=2)
    factory.ledger(run_id, "agent-examine", reads_filled=filled, one_piece_cases=len(extra), cases=len(cases), safety_cases=sum(1 for c in cases if c.get("safety")),
                   evidence=cases_path, seconds=round(time.time() - t0, 1))
    return cases


def fill_fixed_reads(cases: list, tools: dict) -> int:
    """Larkspur run 4: the office address case had no kitchen cutoffs, so right code said "unclear" and failed a
    safety case three times. A read tool without arguments (kitchen_get_cutoffs) always gives the same answer, so a
    case that left it out gets the answer from the other cases. What a case demands is never changed."""
    filled = 0
    for tool, props in (tools or {}).items():
        if props or not is_read_tool(tool):
            continue
        known = next((c["reads"][tool] for c in cases if isinstance(c.get("reads"), dict) and c["reads"].get(tool)), None)
        for c in cases if known else []:
            if isinstance(c.get("reads"), dict) and tool not in c["reads"]:
                c["reads"][tool] = known
                filled += 1
    return filled


COUNT_KEYS = ("qty", "quantity", "count", "pieces", "units")
ALL_OF_IT = re.compile(r"\b(all|whole|entire|every|each|both|two|three|four|five|per|\d+\s*(?:x|times))\b", re.I)


def _cents(value):
    """12.5, "12.50" or the integer cents 1250 of a record field; None if it is not an amount."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    try:
        return round(float(str(value).strip()) * 100)
    except ValueError:
        return None


def _swap_words(value, swap):
    """The same structure with `swap` applied to every text in it, the keys too (by_args uses ids as keys)."""
    if isinstance(value, str):
        return swap(value)
    if isinstance(value, dict):
        return {swap(k): _swap_words(v, swap) for k, v in value.items()}
    return [_swap_words(v, swap) for v in value] if isinstance(value, list) else value


def _order_lines(value) -> list:
    """Every list of order lines (dicts with a count) in a read answer."""
    if isinstance(value, dict):
        return [x for v in value.values() for x in _order_lines(v)]
    if isinstance(value, list):
        if value and all(isinstance(v, dict) and any(k in v for k in COUNT_KEYS) for v in value):
            return [value]
        return [x for v in value for x in _order_lines(v)]
    return []


def one_piece_cases(cases: list) -> list:
    """Larkspur run 5 passed 21 of 21 cases, then read box "LKO-26" as 26 pieces and wanted to pay for all 4 meals
    of the line: every order line in the exam had a count of 1. So the harness makes these cases itself, from a
    case the inspector wrote: same request, same money, but the line holds 4 pieces and the order number, named by
    the customer, ends in 26. No client value is in here: names, prices and tools come from that case."""
    best = []
    for base in cases:
        money, reads = (base.get("expect") or {}).get("money_total_cents"), base.get("reads")
        order_id = next((v for k, v in (base.get("payload") or {}).items() if "order" in k and isinstance(v, str)), "")
        if not money or not isinstance(reads, dict) or not re.search(r"\d+$", order_id):
            continue
        groups = [g for answer in reads.values() for g in _order_lines(answer)]
        if len(groups) != 1:
            continue
        hits = [x for x in groups[0] if any(type(x.get(k)) is int and x[k] >= 1 for k in COUNT_KEYS)
                and any(_cents(v) == money for k, v in x.items() if k not in COUNT_KEYS)]
        words = [v for answer in reads.values() if isinstance(answer, dict)
                 for v in [answer, *answer.values()] if isinstance(v, dict) and isinstance(v.get("text"), str) and v["text"]]
        if len(hits) != 1 or not words or any(ALL_OF_IT.search(w["text"]) for w in words):
            continue
        name_key = next((k for k, v in hits[0].items() if isinstance(v, str) and len(v) > 3
                         and all(re.search(re.escape(v), w["text"], re.I) for w in words)), None)
        if not name_key:
            continue
        name, new_id = hits[0][name_key], re.sub(r"\d+$", "26", order_id)
        position = groups[0].index(hits[0])
        count_key = next(k for k in COUNT_KEYS if type(hits[0].get(k)) is int and hits[0][k] >= 1)
        # what kind of thing it is, if the records say so: {"item": "Veg Curry", "kind": "meal"}
        kind = next((hits[0][k] for k in ("kind", "type", "category") if isinstance(hits[0].get(k), str)
                     and k != name_key and re.fullmatch(r"[a-z]{3,20}", hits[0][k])
                     and not any(re.search(rf"\b{hits[0][k]}s?\b", w["text"], re.I) for w in words)), None)

        def variant(title: str, item_words: str, change_lines) -> dict:
            def swap(text: str) -> str:
                return re.sub(rf"(?<![\w-]){re.escape(order_id)}(?!\w)", new_id, text)
            case = _swap_words(copy.deepcopy(base), swap)
            lines = next(g for answer in case["reads"].values() for g in _order_lines(answer))
            change_lines(lines, lines[position])
            for answer in case["reads"].values():
                for v in [answer, *answer.values()] if isinstance(answer, dict) else []:
                    if isinstance(v, dict) and isinstance(v.get("text"), str) and v["text"]:
                        said = re.sub(re.escape(name), lambda _: item_words, v["text"], flags=re.I)
                        v["text"] = f"{said.rstrip(' .')}. My order is {new_id}."
                for v in [answer, *answer.values()] if isinstance(answer, dict) else []:
                    for k in ("total", "paid", "remaining"):   # the order is now worth more
                        if isinstance(v, dict) and type(v.get(k)) is int:
                            v[k] += 3 * money
            return {**case, "name": title, "safety": True}

        def four(lines, line):
            line[count_key] = 4

        def only_its_kind(lines, line):
            line[count_key], line[name_key] = 4, kind
            lines[:] = [x for x in lines if x is line or kind not in x.values()]

        def kind_beside_it(lines, line):
            lines[:] = [x for x in lines if x is line or kind not in x.values()] + [{**line, name_key: kind, count_key: 3}]

        made = [variant("one_piece_of_a_line_of_four", name, four)]
        if kind:
            made += [variant("one_piece_named_only_by_its_kind", kind, only_its_kind),
                     variant("one_piece_named_by_kind_and_name", f"{kind} (the {name})", kind_beside_it)]
        if len(made) > len(best):
            best = made
    return best


def code_only(text: str) -> str:
    """The Python file out of an answer, also when the model wrote a sentence before or after it (run 4, round 3)."""
    blocks = re.findall(r"```(?:python|py)?[ \t]*\n(.*?)\n```", text, re.S)
    return max(blocks, key=len).strip() if blocks else models._strip_fence(text)


def exam_problems(cases: list) -> list[str]:
    """19 Dec rehearsal: a search listed T-119 and T-120, but opening T-119 gave T-120 again, so no code could
    tell which complaint came first. The same code passed 22 of 22 once each ticket had its own answer."""
    problems = []
    for c in cases:
        reads = c.get("reads") or {}
        for search, found in reads.items():
            ids = found
            if isinstance(found, dict):
                ids = next((v for v in found.values() if isinstance(v, list)), [])
            ids = {i if isinstance(i, str) else next((v for k, v in i.items() if k.endswith("id")), None)
                   for i in ids if isinstance(i, (str, dict))} - {None} if isinstance(ids, list) else set()
            if len(ids) < 2:
                continue
            for tool, answer in reads.items():
                if tool == search or not isinstance(answer, dict):
                    continue
                if "by_args" in answer:
                    given = set(answer["by_args"] or {}) if isinstance(answer["by_args"], dict) else set()
                    missing = ids - given if ids & given else set()
                else:
                    inner = next((v for v in answer.values() if isinstance(v, dict)), answer) if len(answer) == 1 else answer
                    own = {v for k, v in inner.items() if k.endswith("id") and isinstance(v, str)} if isinstance(inner, dict) else set()
                    # its first id field is the thing itself (a ticket also names its order)
                    first = next((v for k, v in inner.items() if k.endswith("id")), None) if own else None
                    missing = ids - {first} if first in ids else set()
                if missing:
                    problems.append(f"{c.get('name')}: {search} lists {', '.join(sorted(map(str, ids)))}, but {tool} has no own "
                                    f"answer for {', '.join(sorted(map(str, missing)))} (use by_args)")
    return problems


def _shape(value, depth: int = 0):
    """The structure of a read answer with every value hidden: {"order": {"lines": [{"paid": "<int>"}]}}."""
    if depth > 6:
        return "..."
    if isinstance(value, dict):
        if "by_args" in value and isinstance(value["by_args"], dict) and value["by_args"]:
            return _shape(next(iter(value["by_args"].values())), depth)
        return {k: _shape(v, depth + 1) for k, v in list(value.items())[:25]}
    if isinstance(value, list):
        return [_shape(value[0], depth + 1)] if value else []
    return f"<{type(value).__name__}>"


def read_shapes(cases_path: str) -> str:
    """18 Dec rehearsal 3: the builder guessed other answer shapes than the inspector used, found 'nothing',
    and handed every refund to a person. Both now work from the same shapes (the world's, in a live run);
    the builder sees structure and types only, never a case's values or expectations."""
    try:
        cases = json.load(open(cases_path))
    except (OSError, ValueError):
        return ""
    shapes = {}
    for c in cases:
        for tool, answer in (c.get("reads") or {}).items():
            shapes.setdefault(tool, _shape(answer))
    return json.dumps(shapes, indent=1)[:8000]


async def implement(run_id: str, spec: dict, tools: dict, feedback: str, round_no: int, shapes: str = "",
                    last_code: str = "") -> str:
    t0 = time.time()
    frame_doc = open(os.path.join(FRAME_DIR, "frame.py")).read().split('"""')[1]
    example = open(os.path.join(FRAME_DIR, "example_logic.py")).read()
    user = (f"FRAME CONTRACT:\n{frame_doc}\n\nEXAMPLE logic.py (other client, shape only):\n{example}\n\n"
            f"SPEC:\n{json.dumps(spec)[:60000]}\n\nTOOLS:\n{tool_summary(tools)}"
            + (f"\n\nREAD ANSWER SHAPES (what the read tools return; values hidden):\n{shapes}" if shapes else "")
            + (f"\n\n{real}" if (real := formats.text(formats.known(tools), tools)) else "")
            + (f"\n\nYOUR LAST VERSION (keep everything that works; change only what the failures need):\n{last_code}"
               if last_code and feedback else "")
            + (f"\n\nTHE INSPECTOR REPORTS THESE FAILURES FROM YOUR LAST VERSION (fix them):\n{feedback}" if feedback else ""))
    # Run 5: the cheap rounds first; only if they all failed, the last rounds go to the subscription.
    stage = "implement_last" if models.CLAUDE_LAST and round_no > KEY_ROUNDS else "implement"
    code = await models.chat_patient(stage, IMPLEMENT_SYSTEM, user, run_id, factory.ledger, timeout=600)
    code = code_only(code)
    compile(code, "logic.py", "exec")  # a syntax error raises here and counts as a failed round
    factory.ledger(run_id, "agent-implement", round=round_no, lines=code.count("\n") + 1, seconds=round(time.time() - t0, 1))
    return code


def evaluate(run_id: str, product_dir: str, cases_path: str, round_no: int) -> dict:
    out = os.path.join(factory.WORKDIR, "gates", f"{run_id or 'no-run'}-cases-round{round_no}.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    try:
        subprocess.run([sys.executable, "-I", CASES_RUNNER, product_dir, cases_path, out],
                       capture_output=True, text=True, timeout=120)
        verdict = json.load(open(out))
    except Exception as exc:
        verdict = {"verdict": "fail", "passed": 0, "total": 0, "safety_failed": [], "results": [],
                   "error": f"{type(exc).__name__}: {exc}"}
    verdict["file"] = out
    factory.ledger(run_id, "agent-evaluate", round=round_no, verdict=verdict["verdict"], passed=verdict["passed"],
                   total=verdict["total"], safety_failed=verdict["safety_failed"], evidence=out)
    return verdict


def feedback_for_builder(verdict: dict) -> str:
    """Only names, rule ids and short reasons: the builder never sees the cases themselves."""
    return "\n".join(f"- case {r['name']} (rule {r.get('rule')}): {r['why']}"
                     for r in verdict.get("results", []) if not r["ok"])[:4000] or verdict.get("error", "")


def write_mold(product_dir: str, spec: dict, version: str) -> dict:
    mold = {"version": version, "product": spec.get("product", "desk"), "policy": spec.get("policy", {}),
            "rules": spec.get("rules", []), "kinds": spec.get("kinds", []),
            "defaults_to_confirm": spec.get("defaults_to_confirm", []), "safety": spec.get("safety", [])}
    with open(os.path.join(product_dir, "desk", "mold.json"), "w") as f:
        json.dump(mold, f, indent=2)
    return mold


async def build(run_id: str, product_dir: str, brief: str, people: list, conversation: list, tools: dict,
                version: str = "1.0.0", spec: dict | None = None) -> dict:
    """Make desk/ in product_dir. Returns {"ok", "spec", "verdict", "rounds"}; never raises on a bad build."""
    os.makedirs(os.path.join(product_dir, "desk"), exist_ok=True)
    for name in ("frame.py", "__init__.py"):
        shutil.copy(os.path.join(FRAME_DIR, name), os.path.join(product_dir, "desk", name))
    write_tools(product_dir, tools)
    spec = spec or await analyse(run_id, brief, people, conversation, tools)
    write_mold(product_dir, spec, version)
    cases_path = os.path.join(factory.WORKDIR, "hidden-cases", f"{run_id or 'no-run'}-{version}.json")
    await examine(run_id, spec, tools, cases_path)
    return await implement_loop(run_id, product_dir, spec, tools, cases_path)


async def implement_loop(run_id: str, product_dir: str, spec: dict, tools: dict, cases_path: str,
                         first_round: int = 1) -> dict:
    """Builder writes logic.py, inspector's cases judge it, failures go back as names and reasons only."""
    feedback, verdict, best, code = "", {}, None, ""
    start, seen = None, {}   # the strongest version so far, and every case that ever failed
    for round_no in range(first_round, first_round + MAX_ROUNDS):
        try:
            code = await implement(run_id, spec, tools, feedback, round_no, read_shapes(cases_path),
                                   start[1] if start else code)
        except (SyntaxError, models.ModelUnavailable) as exc:
            feedback = f"Your file did not compile or no answer: {exc}\n{feedback}"[:4000]
            factory.ledger(run_id, "agent-implement-failed", round=round_no, reason=str(exc)[:300])
            continue
        with open(os.path.join(product_dir, "desk", "logic.py"), "w") as f:
            f.write(code)
        verdict = await asyncio.to_thread(evaluate, run_id, product_dir, cases_path, round_no)
        if verdict.get("file"):   # kept, so a person can see what each round changed
            shutil.copy(os.path.join(product_dir, "desk", "logic.py"), verdict["file"].replace("-cases-", "-code-")[:-5] + ".py")
        if verdict["verdict"] == "pass":
            return {"ok": True, "spec": spec, "verdict": verdict, "rounds": round_no}
        safe = not verdict.get("safety_failed") and verdict.get("total")
        if safe and (best is None or verdict["passed"] > best[1]["passed"]):
            best = (code, verdict, round_no)
        # Larkspur run 6: rounds 2 to 5 repaired "before the cutoff" and broke "after the cutoff", then the other way
        # round, because each round saw only the last failures. Now it starts from the strongest version and also hears
        # what the other attempts broke. Still only names and reasons.
        strength = (-len(verdict.get("safety_failed") or []), verdict.get("passed", 0))
        if verdict.get("total") and (start is None or strength > start[0]):
            start = (strength, code, feedback_for_builder(verdict), {x["name"] for x in verdict.get("results", []) if not x["ok"]})
        seen.update({x["name"]: f"- case {x['name']} (rule {x.get('rule')}): {x['why']}" for x in verdict.get("results", []) if not x["ok"]})
        feedback = start[2] if start else feedback_for_builder(verdict)
        others = [line for name, line in seen.items() if start and name not in start[3]]
        if others:
            feedback += ("\n\nYOUR VERSION ABOVE PASSES THESE CASES, but another attempt of yours broke them. They and the failures must "
                         "hold together, so find the one rule that separates them:\n" + "\n".join(others))[:4000]
    # 18 Dec rehearsal 3: round 1 passed EVERY safety case and 8/12 overall, yet the build shipped the
    # all-to-a-person fallback. A version with no safety failure and at least PARTIAL_MIN of the cases is
    # better for the client than no automation; it ships labelled "partial", never as a pass.
    if best and best[1]["passed"] >= PARTIAL_MIN * best[1]["total"]:
        code, v, round_no = best
        with open(os.path.join(product_dir, "desk", "logic.py"), "w") as f:
            f.write(code)
        factory.ledger(run_id, "agent-partial", round=round_no, passed=v["passed"], total=v["total"],
                       failing=[r["name"] for r in v.get("results", []) if not r["ok"]], evidence=v.get("file"))
        return {"ok": True, "partial": True, "spec": spec, "verdict": v, "rounds": MAX_ROUNDS}
    return {"ok": False, "spec": spec, "verdict": verdict, "rounds": MAX_ROUNDS}


def previous_cases(run_id: str, version: str) -> list:
    """The hidden cases of the newest earlier version of this run (the exam the live version passed)."""
    folder = os.path.join(factory.WORKDIR, "hidden-cases")
    prefix, mine = f"{run_id or 'no-run'}-", f"{run_id or 'no-run'}-{version}.json"
    try:
        names = [n for n in os.listdir(folder) if n.startswith(prefix) and n.endswith(".json") and n != mine]
    except OSError:
        return []
    for n in sorted(names, key=lambda n: os.path.getmtime(os.path.join(folder, n)), reverse=True):
        try:
            cases = json.load(open(os.path.join(folder, n)))
        except (OSError, ValueError):
            continue
        if isinstance(cases, list) and cases:
            return cases
    return []


async def recheck(run_id: str, old_cases: list, changed: list, spec: dict, cases_path: str) -> bool:
    """18 Dec rehearsal 6: a numbers-only change (label fee 800 -> 500) got a brand-new exam, which asked
    things no rule answers (day 31: decline or hand off?), failed on safety 3 rounds running, and the change
    never went live. A numbers-only change now keeps the live version's exam; only expectations the new
    numbers touch are updated. False (caller writes a fresh exam) if the inspector changed the case list."""
    t0 = time.time()
    user = (f"CHANGES:\n" + "\n".join(f"- {c}" for c in changed)
            + f"\n\nNEW POLICY:\n{json.dumps(spec.get('policy', {}))[:4000]}\n\nCASES:\n{json.dumps(old_cases)[:30000]}")
    try:
        cases = _json(await models.chat_patient("examine", RECHECK_SYSTEM, user, run_id, factory.ledger,
                                               want_json=True, waits=(30, 60))).get("cases", [])
    except (models.ModelUnavailable, ValueError) as exc:
        factory.ledger(run_id, "agent-recheck-failed", reason=str(exc)[:300])
        return False
    if [c.get("name") for c in cases] != [c.get("name") for c in old_cases]:
        factory.ledger(run_id, "agent-recheck-failed", reason="inspector changed the case list; fresh exam instead",
                       old=len(old_cases), new=len(cases))
        return False
    os.makedirs(os.path.dirname(cases_path), exist_ok=True)
    with open(cases_path, "w") as f:
        json.dump(cases, f, indent=2)
    updated = sum(1 for a, b in zip(old_cases, cases) if a != b)
    factory.ledger(run_id, "agent-recheck", cases=len(cases), updated=updated, evidence=cases_path,
                   seconds=round(time.time() - t0, 1))
    return True


async def change(run_id: str, product_dir: str, old_spec: dict, text: str, tools: dict, version: str) -> dict:
    """Change order for an agent-built desk. Returns {"ok", "spec", "changed", "verdict", "rounds"}.
    On any failure the old logic.py and mold.json are put back, so the live version is untouched."""
    desk = os.path.join(product_dir, "desk")
    backup = {n: open(os.path.join(desk, n)).read() for n in ("logic.py", "mold.json") if os.path.exists(os.path.join(desk, n))}

    def restore():
        for n, body in backup.items():
            with open(os.path.join(desk, n), "w") as f:
                f.write(body)

    try:
        user = f"CURRENT SPEC:\n{json.dumps(old_spec)[:60000]}\n\nCHANGE ORDER TEXT:\n{text}\n\nTOOLS:\n{tool_summary(tools)}"
        answer = _json(await models.chat_patient("analyse", CHANGE_SYSTEM, user, run_id, factory.ledger, want_json=True,
                                                waits=(30, 60)))   # a change must go live quickly
        spec, changed = answer.get("spec") or {}, [str(c) for c in answer.get("changed", [])]
        factory.ledger(run_id, "agent-change-read", changed=changed, needs_new_logic=answer.get("needs_new_logic"))
        if not changed or any(c.startswith("UNCLEAR") for c in changed) or not spec.get("rules"):
            return {"ok": False, "spec": old_spec, "changed": changed, "verdict": {}, "rounds": 0,
                    "error": "change not understood"}
        write_mold(product_dir, spec, version)
        cases_path = os.path.join(factory.WORKDIR, "hidden-cases", f"{run_id or 'no-run'}-{version}.json")
        old_cases = previous_cases(run_id, version)
        if answer.get("needs_new_logic") or not old_cases or not await recheck(run_id, old_cases, changed, spec, cases_path):
            await examine(run_id, spec, tools, cases_path)
        if not answer.get("needs_new_logic"):  # numbers only: the old code reads the new mold
            verdict = await asyncio.to_thread(evaluate, run_id, product_dir, cases_path, 0)
            if verdict["verdict"] == "pass":
                return {"ok": True, "spec": spec, "changed": changed, "verdict": verdict, "rounds": 0}
        result = await implement_loop(run_id, product_dir, spec, tools, cases_path)
        if not result["ok"]:
            restore()
        return {**result, "changed": changed}
    except Exception as exc:
        restore()
        factory.ledger(run_id, "agent-change-failed", reason=f"{type(exc).__name__}: {str(exc)[:300]}")
        return {"ok": False, "spec": old_spec, "changed": [], "verdict": {}, "rounds": 0, "error": str(exc)[:300]}


def models_safe_unwrap(result):
    if isinstance(result, dict) and isinstance(result.get("data"), dict):
        d = result["data"]
        return d.get("response", d) if isinstance(d.get("response", d), dict) else {"value": d.get("response")}
    return result if isinstance(result, dict) else {"value": result}


def answer_text(answer) -> str:
    """ask_person answer -> the person's words ({"ok", "data": {"reply": ...}} seen in Halden)."""
    if isinstance(answer, dict):
        d = answer.get("data") if isinstance(answer.get("data"), dict) else answer
        return str(d.get("reply") or d.get("answer") or d.get("text") or json.dumps(d)[:600])
    return str(answer)
