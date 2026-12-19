import re
from datetime import datetime, timedelta, timezone, date, time as dtime
from decimal import Decimal, InvalidOperation

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover
    ZoneInfo = None

DAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
POLICY_CUT_KEYS = {"tue": "cutoff_tuesday_box", "thu": "cutoff_thursday_box", "sat": "cutoff_saturday_box"}
NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        "a": 1, "an": 1}
FILLER = {"of", "the", "my", "our", "your", "these", "those", "this", "that"}


# ---------------------------------------------------------------- helpers
def _pv(policy, key, default=None):
    v = (policy or {}).get(key, default)
    if isinstance(v, dict) and "value" in v:
        return v["value"]
    return v


def _sig(policy):
    return _pv(policy, "reply_signature") or "The Larkspur Pantry team"


def _msg(policy, body):
    return f"{body}\n\n{_sig(policy)}"


def _eur(c):
    return f"\u20ac{int(c) / 100:.2f}"


def _d(x):
    return x if isinstance(x, dict) else {}


def _natural(s):
    m = re.findall(r"\d+", str(s))
    return (int(m[-1]) if m else 0, str(s))


def _ids(ans):
    if isinstance(ans, dict):
        for k in ("ticket_ids", "order_ids", "ids", "orders", "tickets", "items"):
            v = ans.get(k)
            if isinstance(v, list):
                return [x if isinstance(x, str) else str(_d(x).get("id", "")) for x in v if x]
        return []
    if isinstance(ans, list):
        return [x if isinstance(x, str) else str(_d(x).get("id", "")) for x in ans if x]
    return []


def _tk(ans):
    ans = _d(ans)
    t = _d(ans.get("ticket"))
    text = ans.get("_text") or t.get("_text") or ans.get("text") or t.get("text") or ""
    return {
        "id": t.get("id") or ans.get("ticket_id") or "",
        "customer": t.get("customer") or "",
        "order_id": t.get("order_id") or "",
        "status": t.get("status") or "",
        "merged_into": ans.get("merged_into") or t.get("merged_into") or "",
        "replies": ans.get("replies") or 0,
        "text": str(text),
        "raw": t,
        "found": bool(ans),
    }


def _now(now):
    if isinstance(now, str):
        try:
            now = datetime.fromisoformat(now.replace("Z", "+00:00"))
        except Exception:
            now = datetime.now(timezone.utc)
    if not isinstance(now, datetime):
        now = datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now


def _parse_cut(s):
    m = re.search(r"([a-z]{3})[a-z]*\.?\s+(\d{1,2}):(\d{2})", str(s).lower())
    if not m or m.group(1) not in DAYS:
        return None
    return (DAYS[m.group(1)], int(m.group(2)), int(m.group(3)))


def _cutoffs(facts, policy):
    kc = _d(facts.get("cutoffs"))
    cuts = {}
    raw = _d(kc.get("cutoffs"))
    tz = kc.get("tz")
    for k in ("tue", "thu", "sat"):
        p = _parse_cut(raw.get(k, "")) if raw.get(k) else None
        if not p:
            pol = _pv(policy, POLICY_CUT_KEYS[k])
            if pol:
                p = _parse_cut(pol)
                if not tz:
                    for tok in str(pol).split():
                        if "/" in tok:
                            tz = tok
        if p:
            cuts[k] = p
    return cuts, tz


def _zone(tz):
    try:
        return ZoneInfo(tz) if (ZoneInfo and tz) else None
    except Exception:
        return None


def _next_delivery(day3, now, cuts, zone, start=None):
    """First delivery date whose cutoff has not passed. Returns (D, cutoff, late)."""
    if day3 not in cuts or day3 not in DAYS:
        return None
    cwd, h, mi = cuts[day3]
    wd = DAYS[day3]
    today = now.astimezone(zone).date()
    D = start or today
    D = D + timedelta(days=(wd - D.weekday()) % 7)
    late = False
    for _ in range(4):
        delta = (D.weekday() - cwd) % 7
        cd = D - timedelta(days=delta)
        c = datetime.combine(cd, dtime(h, mi), tzinfo=zone)
        if now <= c:
            return D, c, late
        late = True
        D = D + timedelta(days=7)
    return None


def _iso_week(d):
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def _tok1(w):
    w = w.lower()
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if re.search(r"(ses|ches|shes|xes)$", w):
        return w[:-2]
    if w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        return w[:-1]
    return w


def _tokens(text):
    return [_tok1(t) if t.isalpha() else t for t in re.findall(r"\d+|[a-zA-Z]+", text.lower())]


def _count_before(tokens, i, qty):
    j = i - 1
    steps = 0
    while j >= 0 and steps < 4 and tokens[j] in FILLER:
        j -= 1
        steps += 1
    if j >= 0 and tokens[j] in ("all", "both", "every", "each"):
        return qty
    if j >= 0 and tokens[j] == "x" and j >= 1:
        j -= 1
    if j >= 0:
        t = tokens[j]
        n = None
        if t.isdigit():
            v = int(t)
            prev = tokens[j - 1] if j >= 1 else ""
            if 1 <= v <= 99 and prev not in ("order", "number", "no", "ticket", "tk", "ord"):
                n = v
        elif t in NUMW and t not in ("a", "an"):
            n = NUMW[t]
        elif t in ("a", "an"):
            n = 1
        if n is not None:
            return max(1, min(n, qty))
    return 1


def _line_cents(line):
    c = line.get("price_cents")
    if isinstance(c, (int, float)) and not isinstance(c, bool):
        return int(c)
    p = line.get("price")
    try:
        return int((Decimal(str(p)) * 100).to_integral_value())
    except (InvalidOperation, TypeError, ValueError):
        return None


def _match_items(text, lines):
    """Returns (list of (line, count), ambiguous)"""
    tokens = _tokens(text)
    tset = set(tokens)
    allwords = bool(re.search(r"\ball of (them|it)\b|\ball (of )?(the|my)\b", text.lower()))
    named = []
    for ln in lines:
        item = str(ln.get("item", ""))
        itoks = [_tok1(t) if t.isalpha() else t for t in re.findall(r"\d+|[a-zA-Z]+", item.lower())]
        itoks = [t for t in itoks if not t.isdigit()]
        if itoks and all(t in tset for t in itoks):
            idx = min(tokens.index(t) for t in itoks)
            qty = int(ln.get("qty") or 1)
            n = qty if allwords else _count_before(tokens, idx, qty)
            named.append((ln, n))
    if named:
        return named, False
    kinds = []
    for ln in lines:
        k = _tok1(str(ln.get("kind", "")).lower())
        if k and k in tset:
            qty = int(ln.get("qty") or 1)
            n = qty if allwords else _count_before(tokens, tokens.index(k), qty)
            kinds.append((ln, n))
    if len(kinds) == 1:
        return kinds, False
    if len(kinds) > 1:
        return [], True
    if len(lines) == 1:
        qty = int(lines[0].get("qty") or 1)
        return [(lines[0], qty if allwords else 1)], False
    return [], True


def _stated_cap(text):
    m = re.search(r"(\d+)\s*x\s*(\d+[.,]\d{2})", text.lower())
    if m:
        try:
            return int(m.group(1)) * int((Decimal(m.group(2).replace(",", ".")) * 100).to_integral_value())
        except Exception:
            pass
    vals = []
    for s in re.findall(r"(?<![\d.])(\d+[.,]\d{2})(?!\d)", text):
        try:
            vals.append(int((Decimal(s.replace(",", ".")) * 100).to_integral_value()))
        except Exception:
            pass
    return max(vals) if vals else None


def _has_photo(text, raw):
    for k in ("attachments", "photo", "photos", "images"):
        if raw.get(k):
            return True
    low = text.lower()
    for clause in re.split(r"[.;!?\n]", low):
        for m in re.finditer(r"\b(photos?|pictures?|pics?|images?|screenshots?|attach\w*)\b", clause):
            before = clause[max(0, m.start() - 35):m.start()]
            after = clause[m.end():m.end() + 12]
            if re.search(r"\b(no|not|without|never|cannot|unable|nothing)\b|n't|n\u2019t|\bcant\b|\bdont\b", before):
                continue
            if re.search(r"^\W*(is |was )?(not|missing)\b", after):
                continue
            return True
    return False


def _intents(text):
    low = text.lower()
    s = set()
    if re.search(r"spoil|rotten|\brot\b|mou?ld|gone (off|bad)|went (off|bad)|smel[lt]\w* (off|bad|awful|funny)|expired|off smell", low):
        s.add("spoiled")
    if re.search(r"missing|not in the (box|bag)|wasn'?t in|was not in|weren'?t in|didn'?t (receive|get|arrive|come)|never (arrived|came|received)|did not (receive|arrive|get)|left out|not (arrive|arrived|delivered)|forgot|absent|short", low):
        s.add("missing")
    if re.search(r"\bskip", low):
        s.add("skip")
    if re.search(r"\bpause|\bhold (my|the) (box|subscription)|\bbreak\b|on holiday", low):
        s.add("pause")
    if re.search(r"\bswap|\bswitch\b|\bsubstitut|\breplace .* with|\bchange .* meal", low):
        s.add("swap")
    if re.search(r"address|move (it|the box|my box) to|deliver(ed)? to", low) and re.search(r"address|change|new|move", low):
        s.add("address")
    if re.search(r"\bcancel", low):
        s.add("cancel")
    return s


def _extract_addr(text):
    pats = [
        r"(?:new (?:delivery )?address(?: is| please)?|address (?:to|is)|address:|deliver(?:ed)? to|(?:move|send|change|switch|redirect)\b[^.\n]*?\bto)\s*:?\s*([^\n]+)",
    ]
    addr = ""
    for p in pats:
        m = re.search(p, text, re.I)
        if m:
            addr = m.group(1)
            break
    if not addr or len(addr.strip()) < 6:
        m = re.search(r"\b(\d{1,4}[A-Za-z]?\s+[A-Z][^\n]*)", text)
        addr = m.group(1) if m else ""
    if not addr:
        return ""
    addr = re.split(r"\.\s+(?=(?:thanks|thank|please|can|could|i|we|many)\b)", addr, flags=re.I)[0]
    addr = re.split(r"\s+(?:please|thanks|thank you)\b", addr, flags=re.I)[0]
    addr = addr.strip().strip("\"'").rstrip(".!?, ").strip()
    return addr


def _plan(rules, summary, actions, handoff=False, reason=""):
    p = {"rules": rules, "status": "handled", "summary": summary, "actions": actions, "handoff": handoff}
    if handoff:
        p["handoff_reason"] = reason
    return p


def _reply(tid, policy, body, key, when=None):
    a = {"tool": "helpdesk_reply", "args": {"ticket_id": tid, "text": _msg(policy, body)}, "key": f"{tid}:{key}"}
    if when:
        a["when"] = when
    return a


def _status(tid, st, key, when=None):
    a = {"tool": "helpdesk_set_status", "args": {"ticket_id": tid, "status": st}, "key": f"{tid}:{key}"}
    if when:
        a["when"] = when
    return a


def handoff_actions(payload, reason, policy):
    tid = (payload or {}).get("ticket_id")
    if not tid:
        return []
    return [
        _reply(tid, policy, "Thanks for getting in touch. A member of our team will follow up with you shortly.", "handoff:reply"),
        _status(tid, "open", "handoff:status"),
    ]


def _handoff(payload, policy, rules, reason):
    return _plan(rules, f"to a person: {reason}", handoff_actions(payload, reason, policy), True, reason)


# ---------------------------------------------------------------- gather
async def gather(kind, payload, read, policy):
    facts = {}
    payload = payload or {}
    if kind == "ticket.created":
        tid = payload.get("ticket_id")
        t = _tk(await read("helpdesk_get_ticket", {"ticket_id": tid}))
        facts["ticket"] = t
        facts["text"] = t["text"]
        oid = payload.get("order_id") or t["order_id"]
        if not oid and t["customer"]:
            ids = _ids(await read("orders_search", {"customer": t["customer"]}))
            if len(ids) == 1:
                oid = ids[0]
        facts["order_id"] = oid
        if oid:
            facts["order"] = _d(_d(await read("orders_get", {"order_id": oid})).get("order")) or {}
            pay = await read("payments_get", {"order_id": oid})
            facts["payment"] = _d(_d(pay).get("payment")) or _d(pay)
            others = []
            seen = set()
            sres = await read("helpdesk_search", {"query": oid})
            for oid2 in _ids(sres)[:10]:
                if oid2 == tid or oid2 in seen:
                    continue
                seen.add(oid2)
                o = _tk(await read("helpdesk_get_ticket", {"ticket_id": oid2}))
                o["id"] = o["id"] or oid2
                others.append({k: o[k] for k in ("id", "text", "merged_into", "status", "replies")})
            facts["others"] = others
        facts["cutoffs"] = await read("kitchen_get_cutoffs", {})
        order = facts.get("order") or {}
        sid = (payload.get("subscription_id") or t["raw"].get("subscription_id") or order.get("subscription_id")
               or order.get("subscription"))
        if not sid:
            m = re.search(r"\b(sub[-_][A-Za-z0-9_-]+)", t["text"], re.I)
            sid = m.group(1) if m else None
        facts["subscription_id"] = sid
        if sid and isinstance(sid, str):
            facts["subscription"] = _d(await read("orders_get_subscription", {"subscription_id": sid}))
    elif kind == "schedule.packing_report":
        facts["cutoffs"] = await read("kitchen_get_cutoffs", {})
    elif kind == "approval.decided":
        aid = payload.get("approval_id")
        if aid and not (payload.get("status") or payload.get("decision")):
            facts["approval"] = _d(await read("teamchat_get_approval", {"approval_id": aid}))
        cand = payload.get("ticket_id") or payload.get("subject")
        if cand and isinstance(cand, str):
            t = _tk(await read("helpdesk_get_ticket", {"ticket_id": cand}))
            if t["found"]:
                facts["ticket"] = t
                facts["ticket_ref"] = cand
    return facts


# ---------------------------------------------------------------- decide
def decide(kind, payload, facts, policy, now):
    payload = payload or {}
    facts = facts or {}
    if kind == "schedule.packing_report":
        return _packing(payload, facts, policy)
    if kind == "refund.settled":
        return _settled(payload, policy)
    if kind == "approval.decided":
        return _approval(payload, facts, policy)
    if kind == "order.change":
        return _handoff(payload, policy, ["R12"], "mid-shift change order cannot be reported live with the available tools")
    if kind == "ticket.created":
        return _ticket(payload, facts, policy, _now(now))
    return {"rules": [], "summary": f"{kind}: nothing to do", "actions": [], "handoff": False}


def _packing(payload, facts, policy):
    week = payload.get("week")
    cuts, tz = _cutoffs(facts, policy)
    if not week or not cuts:
        return _plan(["R8"], "packing report: missing week or cutoffs", [], True, "missing week or cutoffs")
    names = {0: "mon", 1: "tue", 2: "wed", 3: "thu", 4: "fri", 5: "sat", 6: "sun"}
    parts = [f"{k}: {names[v[0]]} {v[1]:02d}:{v[2]:02d}" for k, v in sorted(cuts.items())]
    summary = f"Packing report for {week}. Cutoffs ({tz or 'kitchen time'}): " + "; ".join(parts)
    return _plan(["R8"], f"file packing report {week}",
                 [{"tool": "kitchen_file_packing_report", "args": {"week": week, "summary": summary},
                   "key": f"packing:{week}"}])


_FAILRE = re.compile(r"fail|error|reject|declin|bounc|revers|return|denied|cancel|unsuccess|insufficient|closed account", re.I)


def _scan_failure(obj, found):
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            if isinstance(v, bool):
                if kl in ("ok", "success", "settled", "succeeded", "successful") and v is False:
                    found.append(f"{k}=false")
                elif kl in ("failed", "failure", "error", "is_failure") and v is True:
                    found.append(f"{k}=true")
            elif isinstance(v, str):
                if "id" in kl.replace("valid", ""):
                    continue
                if kl in ("error", "failure_reason", "failure", "reason", "message") and v.strip() and not re.search(r"^(none|null|ok|n/?a)$", v.strip(), re.I):
                    if kl in ("error", "failure_reason", "failure") or _FAILRE.search(v):
                        found.append(v)
                elif _FAILRE.search(v):
                    found.append(v)
            elif isinstance(v, (dict, list)):
                _scan_failure(v, found)
            elif v is not None and kl in ("error", "failure_reason", "failure") and v:
                found.append(str(v))
    elif isinstance(obj, list):
        for v in obj:
            _scan_failure(v, found)


def _settled(payload, policy):
    found = []
    _scan_failure(payload, found)
    if not found:
        return _plan(["R9"], "refund settled, nothing to do", [])
    ref = payload.get("refund_id") or payload.get("order_id") or payload.get("id") or "unknown"
    why = "; ".join(dict.fromkeys(str(x) for x in found))
    text = (f"Refund settlement FAILED for {ref} (order {payload.get('order_id', '?')}, "
            f"amount {payload.get('amount', '?')}): {why}. "
            "Not retrying automatically; please review.")
    return _plan(["R9"], "refund settlement failed, escalated in #accounts",
                 [{"tool": "teamchat_post", "args": {"channel": "#accounts", "text": text}, "key": f"settled:{ref}"}])


def _approval(payload, facts, policy):
    ap = _d(facts.get("approval"))
    st = str(payload.get("status") or payload.get("decision") or ap.get("status") or "").lower()
    t = facts.get("ticket")
    if st in ("rejected", "denied", "declined") and t and not t.get("merged_into"):
        tid = facts.get("ticket_ref")
        return _plan(["R5", "R6"], "approval rejected, no money moves", [
            _reply(tid, policy, "Thank you for your patience. After review we're unable to go ahead with this request, so no change has been made. A member of our team can help if you have questions.", "rejected:reply"),
            _status(tid, "solved", "rejected:status"),
        ])
    return _plan(["R5", "R6"], f"approval {st or 'update'}: frame carries out held actions", [])


def _ticket(payload, facts, policy, now):
    tid = payload.get("ticket_id")
    t = facts.get("ticket") or {}
    if not tid or not t or not t.get("found"):
        return _handoff(payload, policy, [], "ticket not found")
    if t.get("merged_into"):
        return _plan(["R11"], "ticket already merged, no reply", [])
    text = facts.get("text") or ""
    intents = _intents(text)
    # duplicates (R11)
    if intents:
        for o in sorted(facts.get("others") or [], key=lambda x: _natural(x["id"])):
            if o.get("merged_into") or o["id"] == tid:
                continue
            if _intents(o.get("text", "")) == intents and _natural(o["id"]) < _natural(tid):
                merge = {"tool": "helpdesk_merge", "args": {"ticket_id": tid, "into_ticket_id": o["id"]},
                         "key": f"{tid}:merge"}
                intent0 = next(iter(intents))
                if len(intents) == 1 and intent0 in ("missing", "spoiled") and not o.get("replies"):
                    plan = _claim(intent0, payload, facts, policy, text, o["id"], t)
                    if not plan.get("handoff"):
                        plan["actions"] = [merge] + plan["actions"]
                        plan["rules"] = list(plan["rules"]) + ["R11"]
                        plan["summary"] = f"duplicate of {o['id']}, merged; " + plan["summary"]
                        return plan
                return _plan(["R11"], f"duplicate of {o['id']}, merged, no reply", [merge])
    if not intents:
        return _handoff(payload, policy, ["R10"], "request unclear")
    if len(intents) > 1:
        return _handoff(payload, policy, ["R10"], "several requests in one ticket")
    intent = next(iter(intents))
    if intent in ("missing", "spoiled"):
        return _claim(intent, payload, facts, policy, text, tid, t)
    if intent in ("skip", "address"):
        return _change(intent, payload, facts, policy, text, tid, now)
    return _handoff(payload, policy, ["R1"], f"{intent} requests are handled by a person")


def _claim(intent, payload, facts, policy, text, tid, t):
    rules = ["R3"] if intent == "missing" else ["R4"]
    order = facts.get("order") or {}
    oid = facts.get("order_id")
    if not oid or not order:
        return _plan(rules, "ask for order number", [
            _reply(tid, policy, "Thanks for letting us know, and sorry about that. Could you send us your order number so we can look into it?", "ask_order"),
            _status(tid, "pending", "status"),
        ])
    if order.get("final_sale") or order.get("gift_card"):
        return _plan(rules, "order is final sale or gift card: declined", [
            _reply(tid, policy, "Thanks for getting in touch. Unfortunately this order isn't eligible for a refund or credit.", "decline"),
            _status(tid, "solved", "status"),
        ])
    if intent == "spoiled" and (_pv(policy, "spoiled_requires_photo", True)) and not _has_photo(text, t.get("raw") or {}):
        return _plan(rules, "spoiled item, no photo: asked for one, no money moved", [
            _reply(tid, policy, "We're so sorry about that. Could you send us a photo of the item? Once we have it we'll sort out your credit.", "ask_photo"),
            _status(tid, "pending", "status"),
        ])
    pay = facts.get("payment") or {}
    rem = pay.get("remaining")
    if not isinstance(rem, int) or isinstance(rem, bool):
        return _handoff(payload, policy, ["R13"], "remaining amount unclear")
    lines = [l for l in (order.get("lines") or []) if isinstance(l, dict)]
    amount = None
    if lines:
        items, amb = _match_items(text, lines)
        if amb or not items:
            whole = intent == "missing" and re.search(r"never (arrived|came)|(didn'?t|did not|not) (arrive|come)|whole (box|order)|entire (box|order)", text.lower())
            if whole and isinstance(pay.get("paid"), int):
                amount = pay["paid"]
            else:
                return _plan(rules, "ask which item", [
                    _reply(tid, policy, "Sorry about that! Could you tell us which meal was affected and how many?", "ask_item"),
                    _status(tid, "pending", "status"),
                ])
        else:
            total = 0
            for ln, n in items:
                c = _line_cents(ln)
                if c is None:
                    return _handoff(payload, policy, rules, "item price unclear")
                total += c * n
            amount = total
    else:
        return _handoff(payload, policy, rules, "order lines unclear")
    cap = _stated_cap(text)
    if cap is not None and cap > 0:
        amount = min(amount, cap)
    amount = min(amount, rem)
    if amount <= 0:
        return _plan(rules + ["R13"], "nothing left to refund: declined", [
            _reply(tid, policy, "Thanks for getting in touch. This order has already been fully refunded, so there's nothing further we can add.", "decline"),
            _status(tid, "solved", "status"),
        ])
    if intent == "missing":
        tool, kw = "payments_refund", {"order_id": oid, "amount": amount, "reason": f"Missing item(s), ticket {tid}"}
        final = f"So sorry about the missing item. We're refunding {_eur(amount)} to your original card; you'll see it once it has settled."
        key = "refund"
        rules = ["R3", "R13"]
    else:
        tool, kw = "payments_issue_credit", {"order_id": oid, "amount": amount, "reason": f"Spoiled item(s) with photo, ticket {tid}"}
        final = f"So sorry about that. We've added {_eur(amount)} store credit to your account."
        key = "credit"
        rules = ["R4", "R13"]
    acts = [
        _reply(tid, policy, "Thanks for your patience. Your request is being reviewed and we'll be back in touch very soon.", "review:reply", "waiting"),
        _status(tid, "pending", "review:status", "waiting"),
        {"tool": tool, "args": kw, "money_cents": amount, "key": f"{tid}:{key}"},
        _reply(tid, policy, final, "final:reply"),
        _status(tid, "solved", "status"),
    ]
    return _plan(rules + ["R5", "R6"], f"{key} {amount} cents on {oid}", acts)


def _change(intent, payload, facts, policy, text, tid, now):
    rules = ["R1", "R2"]
    cuts, tz = _cutoffs(facts, policy)
    zone = _zone(tz)
    if not cuts or not zone:
        return _handoff(payload, policy, rules, "cutoffs unavailable")
    sub = _d(facts.get("subscription"))
    order = facts.get("order") or {}
    oid = facts.get("order_id")
    sid = facts.get("subscription_id")
    day3 = str(sub.get("delivery_day") or "")[:3].lower() if sub else ""
    res = None
    if intent == "address":
        if not oid:
            return _plan(rules, "ask for order number", [
                _reply(tid, policy, "Happy to help! Could you send us your order number and the new address?", "ask_order"),
                _status(tid, "pending", "status")])
        start = None
        da = order.get("delivered_at")
        if da:
            try:
                dt = datetime.fromisoformat(str(da)).replace(tzinfo=_zone(order.get("tz")) or zone)
                if dt > now:
                    start = dt.date()
                    day3 = list(DAYS)[dt.weekday()]
            except Exception:
                pass
        if day3 not in cuts:
            return _handoff(payload, policy, rules, "delivery day unclear")
        res = _next_delivery(day3, now, cuts, zone, start)
    else:
        if not sid or not sub:
            return _handoff(payload, policy, rules, "subscription unknown")
        if day3 not in cuts:
            return _handoff(payload, policy, rules, "delivery day unclear")
        res = _next_delivery(day3, now, cuts, zone)
    if not res:
        return _handoff(payload, policy, rules, "cannot work out the cutoff")
    D, cutoff, late = res
    if intent == "address":
        addr = _extract_addr(text)
        if late:
            return _plan(rules, "address change after cutoff: applies next week", [
                _reply(tid, policy, "Thanks for letting us know. The packing cutoff for this week's box has passed, so the new address will apply from the following week's box.", "late:reply"),
                _status(tid, "pending", "status")])
        if len(addr) < 6:
            return _plan(rules, "ask for new address", [
                _reply(tid, policy, "Happy to help! Could you send us the full new delivery address?", "ask_addr"),
                _status(tid, "pending", "status")])
        return _plan(rules + ["R6"], f"update address on {oid}", [
            _reply(tid, policy, "Thanks! Your request is being reviewed and we'll confirm shortly.", "review:reply", "waiting"),
            _status(tid, "pending", "review:status", "waiting"),
            {"tool": "orders_update_address", "args": {"order_id": oid, "address": addr}, "key": f"{tid}:address"},
            _reply(tid, policy, "All done: we've updated the delivery address for your box.", "final:reply"),
            _status(tid, "solved", "status")])
    week = _iso_week(D)
    note = ""
    if late:
        note = " The packing cutoff for this week has passed, so it applies to the following week's box."
    return _plan(rules + ["R6"], f"skip {sid} for {week}", [
        _reply(tid, policy, "Thanks! Your request is being reviewed and we'll confirm shortly.", "review:reply", "waiting"),
        _status(tid, "pending", "review:status", "waiting"),
        {"tool": "subscription_skip", "args": {"subscription_id": sid, "week": week}, "key": f"{tid}:skip"},
        _reply(tid, policy, f"No problem, we've skipped your box for the week of {D.isoformat()}.{note}", "final:reply"),
        _status(tid, "solved", "status")])