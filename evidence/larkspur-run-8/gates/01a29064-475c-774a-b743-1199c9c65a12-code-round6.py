import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover
    ZoneInfo = None

WD = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
NUMW = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
        "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
DAYKEY = {"tue": "tue", "thu": "thu", "sat": "sat"}
POLKEY = {"tue": "cutoff_tuesday_box", "thu": "cutoff_thursday_box", "sat": "cutoff_saturday_box"}
GENERIC = {"meal", "item", "piece", "portion", "dish", "box", "pack", "one"}
NUMPAT = r"\d{1,2}|a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve"
ORDV = {"ordered", "order", "bought", "purchased", "paid"}
FOLLOW = {"of", "was", "were", "is", "are", "piece", "pieces", "portion", "portions", "didn", "did",
          "wasn", "weren", "never", "missing", "has", "have", "had", "arrived", "came", "short", "isn"}


def pol(policy, key, default=None):
    v = policy.get(key, default) if isinstance(policy, dict) else default
    if isinstance(v, dict) and "value" in v:
        v = v["value"]
    return v


def sign(policy, text):
    sig = pol(policy, "reply_signature") or "The Larkspur Pantry team"
    return f"{text}\n\n{sig}"


def unwrap(d, key):
    if isinstance(d, dict):
        if isinstance(d.get(key), dict):
            return d[key]
        return d
    return {}


def id_list(ans):
    if isinstance(ans, dict):
        for k in ("ticket_ids", "order_ids", "ids", "orders", "tickets", "items"):
            if isinstance(ans.get(k), list):
                ans = ans[k]
                break
        else:
            ans = next((v for v in ans.values() if isinstance(v, list)), [])
    out = []
    for x in ans if isinstance(ans, list) else []:
        if isinstance(x, dict):
            x = x.get("id") or x.get("order_id") or x.get("ticket_id")
        if x:
            out.append(str(x))
    return out


def stem(w):
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        return w[:-1]
    return w


def toks(s):
    return [stem(x) if x.isalpha() else x for x in re.findall(r"[a-z]+|\d+(?:\.\d+)?", (s or "").lower())]


def classify(text, kindword=""):
    t = (text or "").lower()
    if re.search(r"\b(injur\w*|lawyer|solicitor|sue|sued|poison\w*|hospitali[sz]ed|vomit\w*|ambulance|burnt|burned|burning|fraud)\b|\ba burn\b|\b(to|in) court\b|court (action|case|order)|legal (action|advice|team)|\bsmall claims\b|allergic reaction|(?<!['’\w])ill\b|\bfeel(ing)? sick\b|\bgot sick\b|\bmade (me|us) (ill|sick)\b|\bpolice\b|\bin hospital\b|\bto hospital\b|\bhospital\b.{0,20}\b(because|after)\b", t):
        return "safety"

    def one(t):
        refund = set()
        if re.search(r"missing|didn.?t (get|receive|arrive|come)|did not (get|receive|arrive|come)|never (arrived|came)|not in (the|my) box|wasn.?t in|was not in|left out|not included|forgot|absent|no .{0,20} in (the|my) box", t):
            refund.add("missing")
        if re.search(r"spoil|rotten|mou?ld|gone (off|bad)|went (off|bad)|smell|smelt|expired|sour|inedible", t):
            refund.add("spoiled")
        ch = set()
        if re.search(r"\bpause|on hold|\bhold my", t):
            ch.add("pause")
        if re.search(r"\bskip", t):
            ch.add("skip")
        if re.search(r"\bswap|\bswitch|\bsubstitut|\breplace|change (the|my) meal", t):
            ch.add("swap")
        if re.search(r"address|moving house|\bmoved\b|deliver(ed)? to", t):
            ch.add("address")
        if re.search(r"cancel|unsubscribe", t):
            return "cancel"
        allc = refund | ch
        if len(allc) == 1:
            return next(iter(allc))
        if len(allc) > 1:
            return "mixed"
        return "other"
    r = one(t)
    if r == "other" and kindword:
        r = one(str(kindword).lower().replace("_", " "))
    return r


def has_photo(text, extra=False):
    t = (text or "").lower()
    ok = False
    for m in re.finditer(r"\b(photos?|pictures?|pics?|images?|attachments?|attached|screenshots?)\b", t):
        pre = t[max(0, m.start() - 40):m.start()]
        pre = re.split(r"[.!?\n]", pre)[-1]
        suf = re.split(r"[.!?\n]", t[m.end():m.end() + 20])[0]
        neg = re.search(r"\b(no|not|without|never|cannot|cant|unable|nothing)\b|n't|n’t", pre) or \
            re.search(r"\b(not|unavailable|none)\b|n't", suf)
        if not neg:
            ok = True
    return ok or bool(extra)


def line_cents(line):
    pc = line.get("price_cents")
    if isinstance(pc, int) and not isinstance(pc, bool):
        return pc
    try:
        return int((Decimal(str(line.get("price"))) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except Exception:
        return None


def unit_cents(line):
    # the line price is the price of ONE piece
    return line_cents(line)


def match_lines(text, lines):
    lines = [l for l in lines if isinstance(l, dict)]
    tset = set(toks(text))
    named = []
    for l in lines:
        nt = [t for t in toks(l.get("item")) if t.isalpha()]
        if nt and all(t in tset for t in nt):
            named.append((l, set(nt)))
    if named:
        keep = [l for l, s in named if not any(s < s2 for _, s2 in named)]
        return keep, "named"
    kl = [l for l in lines if l.get("kind") and stem(str(l["kind"]).lower()) in tset]
    if kl:
        return kl, "kind"
    if len(lines) == 1:
        return lines, "single"
    return [], "none"


def num_of(w, allow_a=True):
    if w is None:
        return None
    if w.isdigit():
        v = int(w)
        return v if 0 < v <= 99 else None
    if w in ("a", "an") and not allow_a:
        return None
    return NUMW.get(w)


def count_for(text, line, mode):
    qty = line.get("qty")
    qty = qty if isinstance(qty, int) and not isinstance(qty, bool) and qty > 0 else 1
    t = (text or "").lower()
    tk = toks(text)
    n = None
    numidx = None
    names = []
    m = re.search(r"\b(\d{1,2})\s*(?:x|×)\s*[€$£]?\s*\d+\.\d{2}", t)
    if m:
        n = int(m.group(1))
    if n is None:
        names = [x for x in toks(line.get("item")) if x.isalpha()] if mode == "named" else []
        if mode == "kind":
            names = [stem(str(line.get("kind")).lower())]
        pos = [i for i, x in enumerate(tk) if x in names]
        if pos:
            i = min(pos) - 1
            skip = {"x", "the", "of", "my", "our", "your"} | (GENERIC - {"one"})
            if line.get("kind"):
                skip.add(stem(str(line["kind"]).lower()))
            while i >= 0 and tk[i] in skip:
                i -= 1
            if i >= 0:
                v = num_of(tk[i])
                if v is not None:
                    j = i - 1
                    while j >= 0 and tk[j] in ("the", "a", "an", "my", "our", "these", "those"):
                        j -= 1
                    if j >= 0 and tk[j] == "of":
                        # "... of four Veg Curries": the number is the size of the line, not the count
                        k = j - 1
                        steps = 0
                        while k >= 0 and steps < 6:
                            vv = num_of(tk[k], allow_a=False)
                            if vv is not None:
                                n = vv
                                break
                            k -= 1
                            steps += 1
                    else:
                        n = v
                        numidx = i
    if n is not None and numidx is not None and n > 1:
        # the number before the name may be the size of the order line ("ordered four ..., one is missing")
        other = None
        for x in range(len(tk) - 1):
            if x == numidx:
                continue
            vv = num_of(tk[x], allow_a=False)
            if vv is not None and tk[x + 1] in FOLLOW and tk[x + 1] not in names:
                other = vv
                break
        if other is not None:
            n = other
        else:
            ordered = any(tk[x] in ORDV for x in range(max(0, numidx - 4), numidx))
            if ordered and not re.search(r"\b(they|them|both|all|neither|none|each|every)\b", t):
                n = 1
    if n is None:
        m = re.search(r"\b(" + NUMPAT + r")\s+of\s+(?:the\s+|my\s+|our\s+|these\s+|those\s+)?(?:" + NUMPAT + r")\b", t)
        if m and m.group(1) not in ("a", "an"):
            n = num_of(m.group(1))
    if n is None:
        if re.search(r"\ball (of )?(them|the|my|items|meals)\b|\bboth\b|\beverything\b", t):
            n = qty
        else:
            n = 1
    return max(1, min(n, qty))


def to_dt(now):
    if isinstance(now, datetime):
        d = now
    elif isinstance(now, (int, float)):
        d = datetime.fromtimestamp(now, timezone.utc)
    else:
        s = str(now).replace("Z", "+00:00")
        d = datetime.fromisoformat(s)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d


def parse_cut(s):
    m = re.search(r"([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2}):(\d{2})(?:\s+([A-Za-z_]+/[A-Za-z_]+))?", str(s or ""))
    if not m:
        return None
    wd = WD.get(m.group(1).lower())
    if wd is None:
        return None
    return wd, int(m.group(2)), int(m.group(3)), m.group(4)


def tkey(i):
    nums = re.findall(r"\d+", str(i))
    return (tuple(int(x) for x in nums), str(i))


def week_label(d):
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


async def gather(kind, payload, read, policy):
    facts = {"kind": kind}
    if kind == "ticket.created":
        tid = payload.get("ticket_id")
        traw = await read("helpdesk_get_ticket", {"ticket_id": tid})
        traw = traw if isinstance(traw, dict) else {}
        t = traw.get("ticket") if isinstance(traw.get("ticket"), dict) else {}
        text = traw.get("_text") or t.get("_text") or traw.get("text") or t.get("text") or ""
        facts["text"] = text if isinstance(text, str) else ""
        facts["merged_into"] = traw.get("merged_into") or t.get("merged_into") or ""
        facts["customer"] = t.get("customer") or traw.get("customer") or ""
        facts["ticket_kind"] = t.get("kind") or ""
        facts["attach"] = bool(t.get("attachments") or t.get("photo") or traw.get("attachments") or traw.get("photo"))
        oid = payload.get("order_id") or t.get("order_id") or traw.get("order_id")
        facts["candidates"] = []
        if not oid and facts["customer"]:
            ans = await read("orders_search", {"customer": facts["customer"]})
            c = id_list(ans)
            facts["candidates"] = c
            if len(c) == 1:
                oid = c[0]
        facts["order_id"] = oid
        order = {}
        if oid:
            order = unwrap(await read("orders_get", {"order_id": oid}), "order")
            facts["payments"] = unwrap(await read("payments_get", {"order_id": oid}), "payments")
        facts["order"] = order
        cat = classify(facts["text"], facts["ticket_kind"])
        facts["cat"] = cat
        if facts["merged_into"]:
            return facts
        others = []
        if cat not in ("other", "safety", "mixed", "cancel"):
            ids = []
            if oid:
                ids += id_list(await read("helpdesk_search", {"query": oid}))
            elif facts["customer"]:
                ids += id_list(await read("helpdesk_search", {"query": facts["customer"]}))
            seen = set()
            for i in ids:
                if i == tid or i in seen or len(seen) >= 8:
                    continue
                seen.add(i)
                o = await read("helpdesk_get_ticket", {"ticket_id": i})
                o = o if isinstance(o, dict) else {}
                ot = o.get("ticket") if isinstance(o.get("ticket"), dict) else {}
                others.append({"id": i, "text": o.get("_text") or ot.get("_text") or o.get("text") or ot.get("text") or "",
                               "merged_into": o.get("merged_into") or ot.get("merged_into") or "",
                               "kind": ot.get("kind") or ""})
        facts["others"] = others
        if cat in ("skip", "pause", "swap", "address"):
            facts["cutoffs"] = await read("kitchen_get_cutoffs", {})
            sid = payload.get("subscription_id") or t.get("subscription_id") or traw.get("subscription_id") \
                or (order.get("subscription_id") if isinstance(order, dict) else None)
            facts["sub_id"] = sid
            if sid:
                facts["sub"] = unwrap(await read("orders_get_subscription", {"subscription_id": sid}), "subscription")
    elif kind == "schedule.packing_report":
        facts["cutoffs"] = await read("kitchen_get_cutoffs", {})
    elif kind == "approval.decided":
        aid = payload.get("approval_id")
        ap = {}
        if aid:
            ap = unwrap(await read("teamchat_get_approval", {"approval_id": aid}), "approval")
        facts["approval"] = ap
        cand = payload.get("ticket_id") or (ap.get("subject") if isinstance(ap, dict) else None)
        facts["ticket_ok"] = False
        if cand:
            tr = await read("helpdesk_get_ticket", {"ticket_id": cand})
            if isinstance(tr, dict) and (tr.get("ticket") or tr.get("text") or tr.get("_text")):
                facts["ticket_ok"] = True
                facts["ticket_id"] = cand
                facts["merged_into"] = tr.get("merged_into") or ""
    return facts


def handoff_actions(payload, reason, policy):
    tid = payload.get("ticket_id") if isinstance(payload, dict) else None
    if not tid:
        return []
    return [{"tool": "helpdesk_reply", "args": {"ticket_id": tid, "text": sign(policy, "Thank you for getting in touch. A member of our team will follow up with you soon.")}, "key": "reply"},
            {"tool": "helpdesk_set_status", "args": {"ticket_id": tid, "status": "open"}, "key": "status"}]


def hand(payload, policy, rules, reason):
    return {"rules": rules, "summary": f"to a person: {reason}", "handoff": True, "handoff_reason": reason,
            "actions": handoff_actions(payload, reason, policy)}


def rep(tid, policy, text, waiting=False):
    a = {"tool": "helpdesk_reply", "args": {"ticket_id": tid, "text": sign(policy, text)},
         "key": "reply-waiting" if waiting else "reply"}
    if waiting:
        a["when"] = "waiting"
    return a


def stat(tid, status, waiting=False):
    a = {"tool": "helpdesk_set_status", "args": {"ticket_id": tid, "status": status},
         "key": "status-waiting" if waiting else "status"}
    if waiting:
        a["when"] = "waiting"
    return a


def ask(tid, policy, rules, summary, question):
    return {"rules": rules, "summary": summary, "handoff": False, "actions": [rep(tid, policy, question), stat(tid, "pending")]}


FAIL_RE = re.compile(r"fail|declin|reject|error|denied|bounc|revers|returned|cancel|unsuccess|not settled|unsettled|insufficient|refus|expire|block|unable|dispute|chargeback|problem|not_ok|not ok|closed")
FAILKEY_RE = re.compile(r"fail|declin|reject|error|denied|bounc|revers|chargeback|dispute|unsuccess|refus")
OKKEYS = ("ok", "success", "succeeded", "settled", "paid")
OKWORDS = {"settled", "succeeded", "success", "ok", "paid", "completed", "complete", "done"}


def _falsy(v):
    return v is False or v is None or (isinstance(v, (int, str)) and not isinstance(v, bool) and str(v).strip().lower() in ("0", "false", "no", "", "none", "null"))


def _truthy(v):
    return v is True or (isinstance(v, str) and v.strip().lower() in ("true", "yes", "1"))


def payload_failed(p, depth=0):
    if depth > 4:
        return False
    if isinstance(p, dict):
        for k, v in p.items():
            kl = str(k).lower()
            if kl in OKKEYS and _falsy(v):
                return True
            if FAILKEY_RE.search(kl) and not _falsy(v):
                return True
            if isinstance(v, str) and kl not in ("event", "kind", "type"):
                if FAIL_RE.search(v.lower()):
                    return True
            elif isinstance(v, (dict, list)):
                if payload_failed(v, depth + 1):
                    return True
    elif isinstance(p, list):
        for v in p:
            if payload_failed(v, depth + 1):
                return True
    return False


def payload_ok(p, depth=0):
    if depth > 4:
        return False
    if isinstance(p, dict):
        for k, v in p.items():
            kl = str(k).lower()
            if kl in OKKEYS and _truthy(v):
                return True
            if kl in ("status", "state", "outcome", "result") and isinstance(v, str) and v.strip().lower() in OKWORDS:
                return True
            if isinstance(v, (dict, list)) and payload_ok(v, depth + 1):
                return True
    elif isinstance(p, list):
        return any(payload_ok(v, depth + 1) for v in p)
    return False


def find_key(p, keys, depth=0):
    if depth > 4:
        return None
    if isinstance(p, dict):
        for k in keys:
            if p.get(k):
                return p[k]
        for v in p.values():
            r = find_key(v, keys, depth + 1)
            if r:
                return r
    return None


def accounts_channel(policy):
    rules = pol(policy, "approval_rules")
    if isinstance(rules, list):
        for r in rules:
            if isinstance(r, dict) and r.get("channel") == "#accounts":
                return r["channel"]
    return "#accounts"


def decide(kind, payload, facts, policy, now):
    facts = facts or {}
    payload = payload if isinstance(payload, dict) else {}
    if kind == "schedule.packing_report":
        c = facts.get("cutoffs")
        cuts = c.get("cutoffs") if isinstance(c, dict) else None
        if not isinstance(cuts, dict) or not cuts:
            return hand(payload, policy, ["R8"], "no cutoffs from the kitchen")
        week = payload.get("week")
        if not week:
            week = week_label(to_dt(now).date())
        tz = c.get("tz") or ""
        s = f"Packing cutoffs ({tz}): " + ", ".join(f"{k} {v}" for k, v in cuts.items())
        return {"rules": ["R8"], "summary": f"file packing report {week}", "handoff": False,
                "actions": [{"tool": "kitchen_file_packing_report", "args": {"week": week, "summary": s}, "key": f"packing:{week}"}]}
    if kind == "approval.decided":
        ap = facts.get("approval") if isinstance(facts.get("approval"), dict) else {}
        status = str(ap.get("status") or payload.get("status") or "").lower()
        if status == "rejected" and facts.get("ticket_ok") and not facts.get("merged_into"):
            tid = facts["ticket_id"]
            return {"rules": ["R3", "R5", "R6"], "summary": "approval rejected: no money moves, customer told", "handoff": False,
                    "actions": [rep(tid, policy, "Thank you for your patience. After review we're unable to go ahead with this request. If you have any questions, just reply here and we'll gladly help."),
                                stat(tid, "solved")]}
        return {"rules": ["R3", "R5", "R6"], "summary": f"approval {status or 'unknown'}: held actions are handled by the frame", "handoff": False, "actions": []}
    if kind == "refund.settled":
        if payload_ok(payload) and not payload_failed(payload):
            return {"rules": ["R9"], "summary": "refund settled", "handoff": False, "actions": []}
        oid = find_key(payload, ("order_id", "refund_id", "id", "subject")) or "unknown"
        why = find_key(payload, ("error", "reason", "failure_reason", "failure", "status", "outcome", "result")) or "no reason given"
        txt = f"Refund settlement FAILED for order {oid}: {why}. Please check; the customer has not been told it is paid."
        return {"rules": ["R9"], "summary": "refund settlement failed, escalated in #accounts", "handoff": False,
                "actions": [{"tool": "teamchat_post", "args": {"channel": accounts_channel(policy), "text": txt}, "key": f"settle-failed:{oid}"}]}
    if kind == "order.change":
        return {"rules": ["R6", "R12"], "summary": "order change cannot be reported live with the available tools", "handoff": True,
                "handoff_reason": "order.change needs report_change_live, which is not available", "actions": handoff_actions(payload, "order change", policy)}
    if kind == "ticket.created":
        return decide_ticket(payload, facts, policy, now)
    return {"rules": [], "summary": f"{kind}: nothing to do", "handoff": False, "actions": []}


def decide_ticket(payload, facts, policy, now):
    tid = payload.get("ticket_id")
    if not tid:
        return hand(payload, policy, ["R10"], "no ticket id")
    if facts.get("merged_into"):
        return {"rules": ["R11"], "summary": "ticket already merged: no reply", "handoff": False, "actions": []}
    text = facts.get("text") or ""
    if not text.strip():
        return hand(payload, policy, ["R10"], "empty ticket text")
    cat = classify(text, facts.get("ticket_kind"))
    if cat in ("safety", "cancel", "mixed", "other"):
        return hand(payload, policy, ["R10"], f"case type '{cat}' needs a person")
    order = facts.get("order") if isinstance(facts.get("order"), dict) else {}
    lines = order.get("lines") if isinstance(order.get("lines"), list) else []
    refund_cat = cat in ("missing", "spoiled")

    # duplicates (R11)
    mine = set()
    if refund_cat and lines:
        ml, mode = match_lines(text, lines)
        if mode == "named":
            mine = {str(l.get("item")) for l in ml}
    prim = []
    for o in facts.get("others") or []:
        if o.get("merged_into"):
            continue
        if classify(o.get("text"), o.get("kind")) != cat:
            continue
        if tkey(o["id"]) >= tkey(tid):
            continue
        if refund_cat and lines and mine:
            ol, om = match_lines(o.get("text") or "", lines)
            theirs = {str(l.get("item")) for l in ol} if om == "named" else set()
            if theirs and mine.isdisjoint(theirs):
                continue
        prim.append(o["id"])
    if prim:
        into = sorted(prim, key=tkey)[0]
        return {"rules": ["R11"], "summary": f"duplicate of {into}: merged, no reply", "handoff": False,
                "actions": [{"tool": "helpdesk_merge", "args": {"ticket_id": tid, "into_ticket_id": into}, "key": "merge"}]}

    customer = str(order.get("customer") or facts.get("customer") or "")
    office = customer.startswith("office-")
    extra = ["R6"] if office else []

    if refund_cat:
        return refund_case(payload, facts, policy, tid, cat, text, order, lines, extra)
    return change_case(payload, facts, policy, now, tid, cat, text, order, extra)


def refund_case(payload, facts, policy, tid, cat, text, order, lines, extra):
    rid = "R3" if cat == "missing" else "R4"
    base = [rid] + extra
    if not order or not facts.get("order_id"):
        if len(facts.get("candidates") or []) > 1 or not facts.get("candidates"):
            return ask(tid, policy, base, "ask for order number",
                       "Sorry about that! Could you send us your order number so we can look into it right away?")
        return hand(payload, policy, base, "order not found")
    if order.get("final_sale") or order.get("gift_card"):
        return hand(payload, policy, base + ["R13"], "final sale or gift card order")
    if not lines:
        return hand(payload, policy, base, "order has no lines")
    ml, mode = match_lines(text, lines)
    t = text.lower()
    if mode in ("none", "kind") and len(ml) != 1:
        if mode == "none" and re.search(r"(whole|entire|full) (order|box)|nothing (arrived|came)|never arrived|did not arrive|didn.?t arrive", t):
            return hand(payload, policy, base, "whole order not received")
        return ask(tid, policy, base, "ask which item",
                   "Sorry about that! Could you tell us which item it was, so we can put it right?")
    if cat == "spoiled" and pol(policy, "spoiled_requires_photo", True):
        if not has_photo(text, facts.get("attach")):
            names = ", ".join(str(l.get("item")) for l in ml)
            return ask(tid, policy, base, "spoiled: photo needed, no money moved",
                       f"We're so sorry about the {names}! Could you send us a photo of it? As soon as we have it we'll sort out your refund.")
    total = 0
    units = 0
    prices = set()
    for l in ml:
        c = unit_cents(l)
        if c is None:
            return hand(payload, policy, base, "missing item price")
        n = count_for(text, l, mode)
        total += c * n
        units += n
        prices.add(c)
    decs = [int((Decimal(x) * 100).quantize(Decimal("1"))) for x in re.findall(r"\d+\.\d{2}", text)]
    if decs and total > 0:
        stated = max(decs)
        cap = stated * units if (stated in prices and units > 1) else stated
        total = min(total, cap)
    pay = facts.get("payments") if isinstance(facts.get("payments"), dict) else {}
    rem = pay.get("remaining")
    if not isinstance(rem, int) or isinstance(rem, bool):
        return hand(payload, policy, base + ["R13"], "remaining amount unknown")
    if rem <= 0:
        return hand(payload, policy, base + ["R13"], "nothing remaining to refund")
    total = min(total, rem)
    if total <= 0:
        return hand(payload, policy, base, "refund amount unclear")
    lim = pol(policy, "approval_limit_cents")
    rules = base + ["R13"]
    if isinstance(lim, int) and total >= lim:
        rules.append("R5")
    oid = facts.get("order_id") or order.get("id")
    reason = "missing_item" if cat == "missing" else "spoiled"
    amt = f"€{total / 100:.2f}"
    actions = [
        rep(tid, policy, "Thanks for your patience! Your refund request is being reviewed by our team and we'll update you very soon.", True),
        stat(tid, "pending", True),
        {"tool": "payments_refund", "args": {"order_id": oid, "amount": total, "reason": reason}, "money_cents": total, "key": "refund"},
        rep(tid, policy, f"So sorry about that! We've sent a refund of {amt} to your original card; it will show once your bank has settled it."),
        stat(tid, "solved"),
    ]
    return {"rules": rules, "summary": f"{reason} refund {total} cents on {oid}", "handoff": False, "actions": actions}


def extract_address(text):
    pats = (
        r"(?:new\s+(?:delivery\s+)?address|address(?:\s+change)?|delivery address)\s*(?:is|:|to|-|should be)\s*(.+)",
        r"(?:moved|moving|move|relocat\w+)\s+to\s+(.+)",
        r"(?:deliver(?:ed)?|send|ship|sent|redirect)\b.*?\bto\s+(.+)",
    )
    for pat in pats:
        m = re.search(pat, text, re.I)
        if m:
            a = m.group(1).split("\n")[0].strip()
            a = re.split(r"\.\s+[A-Z]|[!?]\s", a)[0]
            a = re.sub(r"\s+(please|thanks|thank you)\W*$", "", a.strip(), flags=re.I).strip(" .")
            if len(a) >= 8 and re.search(r"\d|,", a):
                return a
    m = re.search(r"\b\d{1,4}[A-Za-z]?\s+[A-Z][A-Za-z'’.-]+(?:\s+[A-Za-z'’.-]+){0,4}(?:,\s*[A-Za-z0-9'’. -]+){0,3}", text)
    if m:
        a = m.group(0).strip(" .,")
        if len(a) >= 8:
            return a
    return None


def change_case(payload, facts, policy, now, tid, cat, text, order, extra):
    rules = ["R1", "R2"] + extra
    sub = facts.get("sub") if isinstance(facts.get("sub"), dict) else {}
    sid = facts.get("sub_id")
    if cat in ("skip", "pause", "swap") and not (sid and sub):
        return hand(payload, policy, rules, "subscription not identified")
    if sub and str(sub.get("status") or "").lower() in ("cancelled", "canceled"):
        return hand(payload, policy, rules, "subscription cancelled")
    day = str(sub.get("delivery_day") or "")[:3].lower()
    tzname = None
    if day not in DAYKEY:
        da = str(order.get("delivered_at") or "")
        try:
            dd = datetime.fromisoformat(da[:16])
            day = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"][dd.weekday()]
            tzname = order.get("tz")
        except Exception:
            day = ""
    if day not in DAYKEY:
        return hand(payload, policy, rules, "delivery day unknown")
    kc = facts.get("cutoffs") if isinstance(facts.get("cutoffs"), dict) else {}
    cuts = kc.get("cutoffs") if isinstance(kc.get("cutoffs"), dict) else {}
    parsed = parse_cut(cuts.get(day)) or parse_cut(pol(policy, POLKEY[day]))
    if not parsed:
        return hand(payload, policy, rules, "cutoff unknown")
    cwd, ch, cm, ctz = parsed
    tzn = kc.get("tz") or ctz or tzname or "Europe/Dublin"
    try:
        tz = ZoneInfo(tzn)
    except Exception:
        return hand(payload, policy, rules, "time zone unknown")
    nl = to_dt(now).astimezone(tz)
    d0 = nl.date()
    while d0.weekday() != WD[day]:
        d0 += timedelta(days=1)
    c = d0 - timedelta(days=1)
    while c.weekday() != cwd:
        c -= timedelta(days=1)
    cut = datetime(c.year, c.month, c.day, ch, cm, tzinfo=tz)
    late = nl >= cut
    D = d0 + timedelta(days=7) if late else d0
    dtxt = f"{D:%A %d %B}"
    latenote = f" Our packing cutoff for your current box has passed, so this applies to the following week ({dtxt})." if late else ""
    wait = rep(tid, policy, "Thanks! Your request is with our team for a quick check and we'll confirm very soon.", True)
    wst = stat(tid, "pending", True)
    t = text.lower()

    if cat == "skip":
        act = {"tool": "subscription_skip", "args": {"subscription_id": sid, "week": week_label(D)}, "key": "skip"}
        msg = f"All done: we've skipped your box for {dtxt}.{latenote}"
    elif cat == "pause":
        m = re.search(r"\b(\d+|a|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s+(?:more\s+)?weeks?\b", t)
        if not m:
            return ask(tid, policy, rules, "ask how long to pause",
                       "Happy to pause your boxes! How many weeks would you like us to pause for?")
        n = int(m.group(1)) if m.group(1).isdigit() else NUMW[m.group(1)]
        if n < 1:
            return ask(tid, policy, rules, "ask how long to pause",
                       "Happy to pause your boxes! How many weeks would you like us to pause for?")
        resume = D + timedelta(days=7 * n)
        act = {"tool": "subscription_pause", "args": {"subscription_id": sid, "until_week": week_label(resume)}, "key": "pause"}
        msg = f"All done: your boxes are paused from {dtxt} for {n} week{'s' if n != 1 else ''}.{latenote}"
    elif cat == "swap":
        m = None
        for mm in re.finditer(r"\b(?:for|with|to|instead)\s+(?:the\s+|a\s+|an\s+)?([^.,;!?\n]+)", text, re.I):
            m = mm
        meal = None
        if m:
            meal = re.sub(r"\s+(please|thanks|thank you|instead)\s*$", "", m.group(1).strip(), flags=re.I).strip()
            known = sub.get("meals") if isinstance(sub.get("meals"), list) else []
            mt = set(toks(meal))
            for k in known:
                kt = set(toks(str(k)))
                if kt and mt and kt == mt:
                    meal = str(k)
        if not meal:
            return ask(tid, policy, rules, "ask which meal",
                       "Happy to swap your meal! Which meal would you like instead?")
        for a in sub.get("allergens") or []:
            if str(a).lower() and str(a).lower() in meal.lower():
                return hand(payload, policy, rules + [], "swap target may contain a declared allergen")
        act = {"tool": "subscription_swap", "args": {"subscription_id": sid, "meal": meal}, "key": "swap"}
        msg = f"All done: we've swapped your meal to {meal} for the box on {dtxt}.{latenote}"
    else:  # address
        oid = facts.get("order_id") or order.get("id")
        addr = extract_address(text)
        if not addr:
            return ask(tid, policy, rules, "ask for new address",
                       "Happy to update your address! Could you send us the full new delivery address?")
        if not oid:
            return hand(payload, policy, rules, "order unknown for address change")
        if late:
            return {"rules": rules, "summary": "address change after cutoff: applies to the following week, person to set up", "handoff": True,
                    "handoff_reason": "address change after cutoff applies to the following week",
                    "actions": [rep(tid, policy, f"Thanks! Our packing cutoff for your current box has passed, so your new address applies from the following week ({dtxt}). A member of our team will follow up to confirm."),
                                stat(tid, "open")]}
        act = {"tool": "orders_update_address", "args": {"order_id": oid, "address": addr}, "key": "address"}
        msg = f"All done: we've updated your delivery address for the box on {dtxt}."
    return {"rules": rules, "summary": f"{cat} for {dtxt}{' (late, following week)' if late else ''}", "handoff": False,
            "actions": [wait, wst, act, rep(tid, policy, msg), stat(tid, "solved")]}