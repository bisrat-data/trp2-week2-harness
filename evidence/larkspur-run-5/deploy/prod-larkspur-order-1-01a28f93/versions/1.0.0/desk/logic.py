import re
from datetime import datetime, timedelta, date

_DAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def _d(x):
    return x if isinstance(x, dict) else {}


def _words(s):
    return re.findall(r"[a-z0-9]+", (s or "").lower())


def _norm(w):
    return w[:-1] if w.endswith("s") and len(w) > 3 else w


def _idkey(s):
    s = str(s)
    n = re.findall(r"\d+", s)
    return (0, int(n[-1]), s) if n else (1, 0, s)


def _match_item(text_words, item):
    iw = [_norm(w) for w in _words(item)]
    tw = set(_norm(w) for w in text_words)
    return bool(iw) and all(w in tw for w in iw)


def _sig(policy):
    return (policy or {}).get("support_signature", "The Larkspur Pantry team")


def _intents(low):
    out = set()
    groups = (
        ("refund", ("missing", "didn't arrive", "did not arrive", "not arrive", "never arrived", "refund", "left out", "wasn't in", "was not in", "money back")),
        ("spoiled", ("spoil", "rotten", "mouldy", "moldy", "gone bad", "smelled", "smelt")),
        ("skip", ("skip",)),
        ("pause", ("pause",)),
        ("cancel", ("cancel",)),
        ("address", ("address",)),
        ("swap", ("swap", "switch", "replace")),
    )
    for name, ws in groups:
        if any(w in low for w in ws):
            out.add(name)
    return out


async def gather(kind, payload, read, policy):
    facts = {}
    if kind == "ticket.created":
        tid = payload.get("ticket_id")
        t = _d(await read("helpdesk_get_ticket", {"ticket_id": tid}))
        tk = _d(t.get("ticket"))
        facts["ticket"] = t
        facts["text"] = (t.get("_text") or tk.get("_text") or t.get("text") or tk.get("text") or "")
        facts["merged_into"] = t.get("merged_into") or ""
        facts["replies"] = t.get("replies") or 0
        oid = payload.get("order_id") or tk.get("order_id")
        facts["order_id"] = oid
        facts["customer"] = tk.get("customer") or ""
        order = {}
        if oid:
            o = _d(await read("orders_get", {"order_id": oid}))
            order = _d(o.get("order")) if "order" in o else o
            facts["order"] = order
            facts["payments"] = _d(await read("payments_get", {"order_id": oid}))
        try:
            facts["cutoffs"] = _d(await read("kitchen_get_cutoffs", {}))
        except Exception:
            facts["cutoffs"] = {}
        dups = []
        seen = set()
        queries = []
        for q in (oid, facts["customer"]):
            if q and q not in queries:
                queries.append(q)
        for q in queries:
            try:
                s = _d(await read("helpdesk_search", {"query": q}))
            except Exception:
                continue
            ids = s.get("ticket_ids") or []
            for oth in ids:
                if oth == tid or oth in seen:
                    continue
                seen.add(oth)
                try:
                    ot = _d(await read("helpdesk_get_ticket", {"ticket_id": oth}))
                except Exception:
                    continue
                otk = _d(ot.get("ticket"))
                dups.append({"id": oth,
                             "text": ot.get("_text") or otk.get("_text") or ot.get("text") or otk.get("text") or "",
                             "customer": otk.get("customer") or "",
                             "order_id": otk.get("order_id") or "",
                             "replies": ot.get("replies") or 0,
                             "merged_into": ot.get("merged_into") or ""})
        facts["dups"] = dups
        text = facts["text"]
        sid = (payload.get("subscription_id") or tk.get("subscription_id") or t.get("subscription_id")
               or order.get("subscription_id") or order.get("subscription"))
        if not sid:
            m = re.search(r"\b(sub[-_][\w-]+)", text, re.I)
            if m:
                sid = m.group(1)
        cands = [sid] if sid else []
        for c in (facts["customer"], oid):
            if c and c not in cands:
                cands.append(c)
        facts["sub_id"] = None
        for c in cands:
            try:
                r = _d(await read("orders_get_subscription", {"subscription_id": c}))
            except Exception:
                r = {}
            if r:
                facts["sub_id"] = c
                facts["sub"] = r
                break
        if not facts["sub_id"] and sid:
            facts["sub_id"] = sid
    elif kind == "schedule.packing_report":
        try:
            facts["cutoffs"] = _d(await read("kitchen_get_cutoffs", {}))
        except Exception:
            facts["cutoffs"] = {}
    return facts


def handoff_actions(payload, reason, policy):
    tid = payload.get("ticket_id")
    if not tid:
        return []
    return [
        {"tool": "helpdesk_reply", "args": {"ticket_id": tid, "text": "Thanks for getting in touch. A member of our team will follow up with you soon.\n\n" + _sig(policy)}},
        {"tool": "helpdesk_set_status", "args": {"ticket_id": tid, "status": "pending"}}]


def _ho(payload, reason, policy, rules):
    return {"rules": rules, "summary": "to a person: " + reason, "handoff": True,
            "handoff_reason": reason, "actions": handoff_actions(payload, reason, policy)}


def _reply(tid, text, policy, status="pending", rules=None, summary=""):
    return {"rules": rules or [], "summary": summary or text, "handoff": False,
            "actions": [
                {"tool": "helpdesk_reply", "args": {"ticket_id": tid, "text": f"{text}\n\n{_sig(policy)}"}},
                {"tool": "helpdesk_set_status", "args": {"ticket_id": tid, "status": status}}]}


def _cut_status(now, cutoffs, day):
    try:
        cm = _d(cutoffs.get("cutoffs"))
        s = cm.get(day)
        if not s:
            return None
        parts = s.strip().lower().split()
        cwd = _DAYS[parts[0][:3]]
        hh, mm = parts[1].split(":")
        dwd = _DAYS[day[:3]]
        tz = None
        try:
            from zoneinfo import ZoneInfo
            tz = ZoneInfo(cutoffs.get("tz") or "Europe/Dublin")
        except Exception:
            tz = None
        n = now
        if isinstance(n, str):
            n = datetime.fromisoformat(n.replace("Z", "+00:00"))
        elif isinstance(n, (int, float)):
            n = datetime.fromtimestamp(n, tz)
        if not isinstance(n, datetime):
            return None
        if n.tzinfo is not None and tz is not None:
            n = n.astimezone(tz)
        n = n.replace(tzinfo=None)
        delta = (dwd - n.weekday()) % 7
        D = n.date() + timedelta(days=delta)
        k = (dwd - cwd) % 7
        cd = D - timedelta(days=k)
        cdt = datetime(cd.year, cd.month, cd.day, int(hh), int(mm))
        return (n <= cdt, D)
    except Exception:
        return None


def _day_of(facts):
    sub = _d(facts.get("sub"))
    dd = sub.get("delivery_day")
    if isinstance(dd, str) and dd[:3].lower() in _DAYS:
        return dd[:3].lower()
    order = _d(facts.get("order"))
    da = order.get("delivered_at")
    if isinstance(da, str):
        try:
            return list(_DAYS)[datetime.fromisoformat(da).weekday()]
        except Exception:
            pass
    return None


def _wk(D):
    y, w, _ = D.isocalendar()
    return f"{y}-W{w:02d}"


def _change(kind_word, payload, facts, policy, now, low, text):
    tid = payload.get("ticket_id")
    cutoffs = _d(facts.get("cutoffs"))
    day = _day_of(facts)
    st = _cut_status(now, cutoffs, day) if day else None
    if st is None:
        return _ho(payload, "cannot determine cutoff", policy, ["R1"])
    is_open, D = st
    if not is_open:
        return _reply(tid, "Thanks for letting us know. Unfortunately the packing cutoff for this week's box has passed, so your change will apply to the following week instead.",
                      policy, "solved", ["R1"], "after cutoff: applies to following week")
    sid = facts.get("sub_id")
    oid = facts.get("order_id")
    sub = _d(facts.get("sub"))

    def done(action, msg, rules):
        return {"rules": rules, "summary": f"{kind_word} before cutoff", "handoff": False,
                "actions": [action,
                            {"tool": "helpdesk_reply", "args": {"ticket_id": tid, "text": f"{msg}\n\n{_sig(policy)}"}},
                            {"tool": "helpdesk_set_status", "args": {"ticket_id": tid, "status": "solved"}}]}

    if kind_word == "address":
        if not oid:
            return _reply(tid, "Could you send us your order number and the new address?", policy, "pending", ["R1"])
        addr = None
        m = re.search(r"address[^:\n]*:\s*(.+)", text, re.I | re.S)
        if m:
            addr = m.group(1)
        else:
            m = re.search(r"\bto\s+(.+)", text, re.I | re.S)
            if m:
                addr = m.group(1)
        if addr:
            addr = re.split(r"\n|(?<=[a-z0-9])\.\s+(?=[A-Z])", addr.strip())[0].strip().rstrip(".")
        if not addr:
            return _reply(tid, "Could you tell us the new delivery address?", policy, "pending", ["R1"])
        return done({"tool": "orders_update_address", "args": {"order_id": oid, "address": addr, "idempotency_key": f"{tid}:address:0"}, "key": f"{tid}:address:0"},
                    "All done, we've updated your delivery address.", ["R1"])
    if not sid:
        return _reply(tid, "Could you tell us your subscription number so we can make this change?", policy, "pending", ["R1"])
    if kind_word == "skip":
        return done({"tool": "subscription_skip", "args": {"subscription_id": sid, "week": _wk(D), "idempotency_key": f"{tid}:skip:0"}, "key": f"{tid}:skip:0"},
                    "All done, we've skipped your box for that delivery.", ["R1"])
    if kind_word == "cancel":
        return done({"tool": "subscription_cancel", "args": {"subscription_id": sid, "idempotency_key": f"{tid}:cancel:0"}, "key": f"{tid}:cancel:0"},
                    "We've cancelled your subscription.", ["R1"])
    if kind_word == "pause":
        m = re.search(r"(\d{4}-W\d{2})", text, re.I)
        if m:
            until = m.group(1).upper()
        else:
            m2 = re.search(r"(\d+|one|two|three|four)\s+week", low)
            if not m2:
                return _reply(tid, "Until which week would you like to pause (e.g. 2025-W20)?", policy, "pending", ["R1"])
            v = m2.group(1)
            n = int(v) if v.isdigit() else {"one": 1, "two": 2, "three": 3, "four": 4}[v]
            until = _wk(D + timedelta(weeks=n))
        return done({"tool": "subscription_pause", "args": {"subscription_id": sid, "until_week": until, "idempotency_key": f"{tid}:pause:0"}, "key": f"{tid}:pause:0"},
                    "We've paused your subscription.", ["R1"])
    if kind_word == "swap":
        m = re.search(r"\b(?:to|for|with|into)\s+(?:the\s+|a\s+)?(.+?)(?:[.!?\n]|$)", text, re.I)
        meal = m.group(1).strip() if m else ""
        if not meal:
            return _reply(tid, "Which meal would you like instead?", policy, "pending", ["R1", "R9"])
        allergens = list(sub.get("allergens") or [])
        for l in _d(facts.get("order")).get("lines") or []:
            if isinstance(l, dict) and meal.lower() in str(l.get("item", "")).lower():
                allergens += list(l.get("allergens") or [])
        mw = set(_norm(w) for w in _words(meal))
        for a in allergens:
            if set(_norm(w) for w in _words(str(a))) <= mw and _words(str(a)):
                return _reply(tid, f"Sorry, we can't swap to that meal because it contains {a}, which is on your allergen list. Could you choose another meal?",
                              policy, "pending", ["R9"], "swap declined: allergen")
        for a in allergens:
            if str(a).lower() in meal.lower():
                return _reply(tid, f"Sorry, we can't swap to that meal because it contains {a}. Could you choose another meal?",
                              policy, "pending", ["R9"], "swap declined: allergen")
        return done({"tool": "subscription_swap", "args": {"subscription_id": sid, "meal": meal, "idempotency_key": f"{tid}:swap:0"}, "key": f"{tid}:swap:0"},
                    "We've swapped your meal.", ["R1", "R9"])
    return _ho(payload, "unknown change", policy, ["R1"])


def _find_dup(tid, facts, low):
    tw0 = set(_words(low))
    my_int = _intents(low)
    best = None
    for d in sorted(facts.get("dups") or [], key=lambda x: _idkey(x.get("id"))):
        if d.get("merged_into"):
            continue
        earlier = _idkey(d.get("id")) < _idkey(tid) or (d.get("replies") or 0) > 0
        if not earlier:
            continue
        otext = str(d.get("text", "")).lower()
        ow = set(_words(otext))
        if not tw0 or not ow:
            continue
        same_c = bool(d.get("customer")) and d.get("customer") == facts.get("customer")
        same_o = bool(d.get("order_id")) and d.get("order_id") == facts.get("order_id")
        if d.get("order_id") and facts.get("order_id") and not same_o:
            continue
        if not (same_c or same_o):
            continue
        j = len(tw0 & ow) / len(tw0 | ow)
        contain = len(tw0 & ow) / min(len(tw0), len(ow))
        oi = _intents(otext)
        shared = bool(my_int & oi)
        if j >= 0.4 or contain >= 0.8:
            best = d
            break
        if shared and (same_o or j >= 0.2):
            best = d
            break
        if same_o and j >= 0.25:
            best = d
            break
    return best


def decide(kind, payload, facts, policy, now):
    if kind == "schedule.packing_report":
        week = payload.get("week")
        c = _d(_d(facts.get("cutoffs")).get("cutoffs"))
        cs = ", ".join(f"{k}: {v}" for k, v in c.items())
        summary = f"Packing report {week}. Cutoffs ({cs}). Changes received after cutoff apply to the following week; late changes are reported live."
        return {"rules": ["R10"], "summary": f"file packing report {week}", "handoff": False,
                "actions": [{"tool": "kitchen_file_packing_report",
                             "args": {"week": week, "summary": summary, "idempotency_key": f"packing:{week}"},
                             "key": f"packing:{week}"}]}
    if kind != "ticket.created":
        return {"rules": [], "summary": f"{kind}: nothing to do", "actions": [], "handoff": False}
    tid = payload.get("ticket_id")
    if facts.get("merged_into"):
        return {"rules": ["R8"], "summary": "merged ticket, no reply", "actions": [], "handoff": False}
    text = facts.get("text") or ""
    low = text.lower()
    d = _find_dup(tid, facts, low)
    if d:
        return {"rules": ["R8"], "summary": f"duplicate of {d['id']}, merged, no reply", "handoff": False,
                "actions": [{"tool": "helpdesk_merge",
                             "args": {"ticket_id": tid, "into_ticket_id": d["id"], "idempotency_key": f"{tid}:merge:0"},
                             "key": f"{tid}:merge:0"}]}
    order = _d(facts.get("order"))
    pay = _d(facts.get("payments"))
    refund_words = any(w in low for w in ("missing", "didn't arrive", "did not arrive", "not arrive", "never arrived", "refund", "left out", "wasn't in", "was not in"))
    spoiled = any(w in low for w in ("spoil", "rotten", "mouldy", "moldy", "gone bad", "smelled", "smelt"))
    kw = None
    if not (refund_words or spoiled):
        for k, ws in (("skip", ("skip",)), ("pause", ("pause",)), ("cancel", ("cancel",)),
                      ("address", ("address",)), ("swap", ("swap", "switch", "replace"))):
            if any(w in low for w in ws):
                kw = k
                break
    if kw:
        return _change(kw, payload, facts, policy, now, low, text)
    if not order or not order.get("lines"):
        if not facts.get("order_id"):
            return _reply(tid, "Could you please send us your order number so we can help?", policy, "pending", ["R2"], "ask for order id")
        return _ho(payload, "order not found or has no lines", policy, ["R2"])
    if not (refund_words or spoiled):
        return _ho(payload, "unclear request", policy, [])
    tw = _words(low)
    lines = [l for l in order.get("lines") if isinstance(l, dict)]
    matched = [l for l in lines if _match_item(tw, l.get("item"))]
    if not matched:
        if len(lines) == 1:
            matched = lines
        else:
            return _reply(tid, "Could you tell us which meal was affected?", policy, "pending", ["R2"], "ask which item")
    if spoiled and not refund_words:
        if policy.get("photo_required_for_spoiled", True):
            if not any(w in low for w in ("photo", "picture", "attached", "image")):
                return _reply(tid, "So sorry about that. Could you send us a photo of the item so we can sort store credit?", policy, "pending", ["R3"], "ask photo")
    total = 0
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
    for l in matched:
        pc = l.get("price_cents")
        if pc is None:
            return _ho(payload, "missing price", policy, ["R2"])
        q = 1
        m = re.search(r"\b(\d+|one|two|three|four|five)\s*(x\s*)?", low)
        if len(matched) == 1 and m:
            v = m.group(1)
            q = int(v) if v.isdigit() else words[v]
            q = max(1, min(q, int(l.get("qty") or 1)))
        total += int(pc) * q
    if "remaining" not in pay:
        return _ho(payload, "payment amount unclear", policy, ["R2"])
    amount = min(total, int(pay["remaining"]))
    if amount <= 0:
        return _ho(payload, "nothing refundable", policy, ["R2"])
    oid = facts.get("order_id")
    if spoiled and not refund_words:
        tool, rule, wording = "payments_issue_credit", "R3", "store credit"
        args = {"order_id": oid, "amount": amount, "reason": "spoiled item", "idempotency_key": f"{tid}:credit:0"}
    else:
        tool, rule, wording = "payments_refund", "R2", "refund"
        args = {"order_id": oid, "amount": amount, "reason": "missing item", "idempotency_key": f"{tid}:refund:0"}
    return {"rules": [rule], "summary": f"{wording} {amount} cents", "handoff": False,
            "actions": [
                {"tool": tool, "args": args, "money_cents": amount, "key": f"{tid}:{wording}:0"},
                {"tool": "helpdesk_reply", "args": {"ticket_id": tid, "text": f"Sorry about that! We're sending a {wording} of {amount/100:.2f} euro.\n\n{_sig(policy)}"}},
                {"tool": "helpdesk_set_status", "args": {"ticket_id": tid, "status": "solved"}}]}