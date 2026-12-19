"""desk/logic.py - Larkspur Pantry box desk."""
import re
from datetime import datetime, timedelta, time as dtime, timezone, date

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover
    ZoneInfo = None

DAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
DAYNAMES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
NUMW = {"one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
        "seven": 7, "eight": 8, "nine": 9, "ten": 10}
NOISE = {"the", "a", "an", "of", "my", "and", "x"}
FILLER = {"the", "of", "my", "our", "your", "those", "these", "their"}
SKIPW = FILLER | {"x", "missing", "spoiled", "spoilt", "bad", "off", "rotten", "whole", "extra", "other", "mouldy", "moldy"}
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8,
          "sep": 9, "oct": 10, "nov": 11, "dec": 12}


def _d(x):
    return x if isinstance(x, dict) else {}


def pv(policy, key, default=None):
    v = _d(policy).get(key, default)
    if isinstance(v, dict) and "value" in v:
        return v["value"]
    return v


def _sig(policy):
    return pv(policy, "reply_signature", "") or ""


def _text_reply(tid, body, policy, extra=None):
    sig = _sig(policy)
    txt = body + (("\n\n" + sig) if sig else "")
    a = {"tool": "helpdesk_reply", "args": {"ticket_id": tid, "text": txt}}
    if extra:
        a.update(extra)
    return a


def _status(tid, st, extra=None):
    a = {"tool": "helpdesk_set_status", "args": {"ticket_id": tid, "status": st}}
    if extra:
        a.update(extra)
    return a


def handoff_actions(payload, reason, policy):
    tid = _d(payload).get("ticket_id")
    if not tid:
        return []
    return [_text_reply(tid, "Thanks for getting in touch. A member of our team will follow up with you shortly.", policy),
            _status(tid, "with_person")]


def _unwrap_order(ans):
    ans = _d(ans)
    o = ans.get("order")
    if isinstance(o, dict):
        return o
    if "lines" in ans or "customer" in ans:
        return ans
    return {}


def _ttext(t):
    t = _d(t)
    tk = _d(t.get("ticket"))
    return (t.get("_text") or tk.get("_text") or t.get("text") or tk.get("text") or "")


def _tokens(s):
    return re.findall(r"[a-z0-9]+(?:[-.][a-z0-9]+)*", (s or "").lower())


def _sing(w):
    if len(w) > 3 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("es") and w[-3] in "sxz":
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def _ntokens(s):
    return [_sing(w) for w in _tokens(s)]


def _classify(text):
    t = " " + (text or "").lower() + " "
    cats = []
    if re.search(r"missing|didn'?t (get|arrive|come)|did not (get|arrive|come)|not in (the|my) box|wasn'?t in|weren'?t in|left out|forgot|absent|never (got|received|arrived|came)|not (there|included|delivered|received)|no .{0,30} in (the|my) box|short of|without (the|my)|(wasn'?t|was not|weren'?t|were not) (there|included)|not arrive|didn'?t show|(is|was|were|are) not in|n'?t (been )?(in|inside|packed|included|delivered|received)|haven'?t (got|received|had)|hasn'?t (arrived|come)|isn'?t (in|there)|not been (packed|included|delivered)", t):
        cats.append("missing")
    if re.search(r"spoil|rotten|\boff\b|mou?ld|gone off|smell|slimy|sour|\bbad\b|went bad|stale|inedible|expired|not fresh|past (its|the) (date|best)|decay|fest", t):
        cats.append("spoiled")
    if "spoiled" in cats and "missing" in cats:
        cats.remove("missing")
    if "cancel" in t:
        cats.append("cancel")
    if re.search(r"\bpause|\bhold my", t):
        cats.append("pause")
    if re.search(r"\bskip", t):
        cats.append("skip")
    if re.search(r"\bswap|\bswitch|replace .* with", t):
        cats.append("swap")
    if re.search(r"\baddress|moving to|moved to|deliver to|relocat", t):
        cats.append("address")
    return cats


def _danger(text):
    t = (text or "").lower()
    return bool(re.search(r"lawyer|solicitor|\bcourt\b|\bsue\b|injur|hospital|food poisoning|\bburn|allerg|anaphyla|reaction", t))


def _tid_key(x):
    m = re.search(r"(\d+)\s*$", str(x))
    return (0, int(m.group(1))) if m else (1, str(x))


def _jacc(a, b):
    sa, sb = set(_tokens(a)), set(_tokens(b))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / float(len(sa | sb))


async def gather(kind, payload, read, policy):
    facts = {}
    payload = _d(payload)
    if kind == "schedule.packing_report":
        c = _d(await read("kitchen_get_cutoffs", {}))
        facts["cutoffs"] = c
        return facts
    if kind != "ticket.created":
        return facts
    tid = payload.get("ticket_id")
    t = _d(await read("helpdesk_get_ticket", {"ticket_id": tid}))
    tk = _d(t.get("ticket"))
    facts["ticket"] = t
    facts["text"] = _ttext(t)
    facts["merged_into"] = t.get("merged_into") or tk.get("merged_into") or ""
    customer = tk.get("customer") or t.get("customer") or ""
    facts["customer"] = customer
    order_id = payload.get("order_id") or tk.get("order_id") or t.get("order_id")
    allergens = []
    sub_hint = None
    extra_ids = []
    if customer:
        s = _d(await read("orders_search", {"customer": customer}))
        orders = s.get("orders") if isinstance(s.get("orders"), list) else []
        facts["customer_orders"] = orders
        for o in orders:
            o = _d(o)
            if o.get("customer") in (customer, None):
                for a in (o.get("allergens") or []):
                    if isinstance(a, str):
                        allergens.append(a.lower())
                if not sub_hint:
                    sub_hint = o.get("subscription_id") or o.get("subscription")
                for k, v in o.items():
                    if k != "allergens" and isinstance(v, str) and v and v != customer:
                        extra_ids.append(v)
        if not order_id:
            ids = [_d(o).get("id") for o in orders if _d(o).get("id")]
            if len(ids) == 1:
                order_id = ids[0]
    facts["allergens"] = sorted(set(allergens))
    facts["order_id"] = order_id
    if order_id:
        facts["order"] = _unwrap_order(await read("orders_get", {"order_id": order_id}))
        facts["payment"] = _d(await read("payments_get", {"order_id": order_id}))
    facts["cutoffs"] = _d(await read("kitchen_get_cutoffs", {}))
    # subscription
    cats = _classify(facts["text"])
    if any(c in cats for c in ("skip", "pause", "swap", "cancel", "address")):
        cands = []
        order_d = _d(facts.get("order"))
        for c in (payload.get("subscription_id"), tk.get("subscription_id"), t.get("subscription_id"),
                  order_d.get("subscription_id"), order_d.get("subscription"), sub_hint):
            if isinstance(c, str) and c:
                cands.append(c)
        for m in re.finditer(r"\b([A-Za-z]{2,}[-_][A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*)\b", facts["text"]):
            cands.append(m.group(1))
        for c in (order_id, customer):
            if isinstance(c, str) and c:
                cands.append(c)
        for c in extra_ids:
            cands.append(c)
        for base in (customer, order_id):
            if isinstance(base, str) and base:
                digits = re.findall(r"\d+", base)
                suffixes = [base] + digits[-1:]
                for sfx in suffixes:
                    for pre in ("sub-", "sub_", "sub", "SUB-"):
                        cands.append(pre + sfx)
                    cands.append(sfx + "-sub")
        seen = set()
        n = 0
        for c in cands:
            if c in seen or n >= 24:
                continue
            seen.add(c)
            n += 1
            ans = _d(await read("orders_get_subscription", {"subscription_id": c}))
            sub = _d(ans.get("subscription")) if isinstance(ans.get("subscription"), dict) else ans
            if not sub or (set(sub.keys()) <= {"error", "message"}):
                continue
            if sub.get("customer") and customer and sub.get("customer") != customer:
                continue
            if sub.get("day") or sub.get("status") or sub.get("id"):
                facts["subscription_id"] = sub.get("id") or c
                facts["subscription"] = sub
                break
    # duplicates
    dups = []
    if not facts["merged_into"]:
        qs = [q for q in (customer, order_id) if q]
        seen = set()
        for q in qs:
            r = _d(await read("helpdesk_search", {"query": q}))
            for oid in (r.get("ticket_ids") or []):
                if oid and oid != tid and oid not in seen:
                    seen.add(oid)
        mycat = _classify(facts["text"])
        for oid in sorted(seen, key=_tid_key):
            if _tid_key(oid) >= _tid_key(tid):
                continue
            ot = _d(await read("helpdesk_get_ticket", {"ticket_id": oid}))
            otk = _d(ot.get("ticket"))
            if ot.get("merged_into") or otk.get("merged_into"):
                continue
            o_oid = otk.get("order_id") or ot.get("order_id")
            if order_id and o_oid and o_oid != order_id:
                continue
            same = (order_id and o_oid == order_id) or \
                   (customer and otk.get("customer") == customer)
            if not same:
                continue
            ocat = _classify(_ttext(ot))
            j = _jacc(facts["text"], _ttext(ot))
            if mycat and ocat:
                if set(mycat) == set(ocat) or (set(mycat) & set(ocat) and j >= 0.5):
                    dups.append(oid)
            elif not mycat:
                dups.append(oid)
            elif j >= 0.25:
                dups.append(oid)
    facts["duplicates"] = dups
    return facts


def _now_dt(now, tzname):
    tz = ZoneInfo(tzname) if ZoneInfo else timezone.utc
    if isinstance(now, str):
        s = now.replace("Z", "+00:00")
        try:
            now = datetime.fromisoformat(s)
        except Exception:
            now = datetime.now(timezone.utc)
    if not isinstance(now, datetime):
        now = datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(tz), tz


def _wk(d):
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def _timing(day, cut, now_local, tz):
    m = re.match(r"\s*([a-z]{3})[a-z]*\s+(\d{1,2}):(\d{2})", str(cut or "").lower())
    wd = DAYS.get(str(day or "").lower()[:3])
    if not m or wd is None or m.group(1) not in DAYS:
        return None
    cw, hh, mm = DAYS[m.group(1)], int(m.group(2)), int(m.group(3))
    today = now_local.date()
    D = today + timedelta(days=(wd - today.weekday()) % 7)
    start = datetime.combine(D, dtime(0, 0), tzinfo=tz)
    cm = None
    for k in range(0, 8):
        d = D - timedelta(days=k)
        if d.weekday() == cw:
            c = datetime.combine(d, dtime(hh, mm), tzinfo=tz)
            if c < start:
                cm = c
                break
    if cm is None:
        return None
    current = now_local < cm
    Dp = D if current else D + timedelta(days=7)
    return current, _wk(Dp), Dp


def _cents(line):
    if isinstance(line.get("price_cents"), int):
        return line["price_cents"]
    try:
        return int(round(float(str(line.get("price")).replace(",", ".")) * 100))
    except Exception:
        return None


def _count_near(toks, idx, end):
    j = idx - 1
    while j >= 0 and toks[j] in SKIPW:
        j -= 1
    if j >= 0:
        w = toks[j]
        if re.fullmatch(r"\d{1,2}", w):
            return int(w)
        m = re.fullmatch(r"(\d{1,2})x", w)
        if m:
            return int(m.group(1))
        if w in NUMW:
            return NUMW[w]
    k = end + 1
    if k < len(toks):
        m = re.fullmatch(r"x(\d+)", toks[k])
        if m:
            return int(m.group(1))
        if toks[k] == "x" and k + 1 < len(toks) and re.fullmatch(r"\d+", toks[k + 1]):
            return int(toks[k + 1])
    return None


def _match_lines(text, lines):
    toks = _ntokens(text)
    raw = _tokens(text)
    allw = bool(re.search(r"\b(all|both|every)\b", (text or "").lower()))
    named, kinds = [], []
    for ln in lines:
        ln = _d(ln)
        itoks = [w for w in _ntokens(ln.get("item", "")) if w not in NOISE]
        if itoks and all(w in toks for w in itoks):
            idxs = [toks.index(w) for w in itoks]
            named.append((ln, min(idxs), max(idxs)))
        else:
            k = _sing(str(ln.get("kind", "")).lower())
            if k and k in toks:
                i = toks.index(k)
                kinds.append((ln, i, i))
    res = []
    chosen = named if named else kinds
    for ln, idx, end in chosen:
        qty = ln.get("qty")
        qty = qty if isinstance(qty, int) and qty > 0 else 1
        n = _count_near(raw, idx, end) if idx < len(raw) else None
        if allw:
            n = qty
        if n is None:
            n = 1
        n = max(1, min(n, qty))
        res.append((ln, n))
    return res, bool(named)


def _named_amount(text):
    t = (text or "").lower()
    vals = []

    def add(m, grp, endpos):
        pre = t[:m.start()].rstrip()
        if pre.endswith("x") or pre.endswith("×") or pre.endswith("@"):
            return
        post = t[endpos:].lstrip()
        if post.startswith("x ") or post.startswith("×"):
            return
        try:
            vals.append(int(round(float(grp.replace(",", ".")) * 100)))
        except Exception:
            pass

    for m in re.finditer(r"(?:€|eur\s?)\s?(\d+(?:[.,]\d{1,2})?)", t):
        add(m, m.group(1), m.end())
    for m in re.finditer(r"(?<![\w.,/-])(\d+[.,]\d{2})(?![\d\w/-])", t):
        add(m, m.group(1), m.end())
    for m in re.finditer(r"(?<![\w.,/-])(\d+)\s*(?:euros?|eur\b|€|back\b|refund|credit)", t):
        add(m, m.group(1), m.end(1))
    return min(vals) if vals else None


def _has_photo(facts):
    t = _d(facts.get("ticket"))
    tk = _d(t.get("ticket"))
    for src in (t, tk):
        for k in ("photo", "photos", "attachments", "attachment", "images"):
            if src.get(k):
                return True
    txt = (facts.get("text") or "").lower()
    if re.search(r"no photo|without (a )?photo|don'?t have (a )?photo|can'?t (send|attach)", txt):
        return False
    return bool(re.search(r"photo|picture|image|attached|attachment|\.jpe?g|\.png", txt))


def _ask(tid, body, policy, rules, summary):
    return {"rules": rules, "summary": summary, "handoff": False,
            "actions": [_text_reply(tid, body, policy), _status(tid, "waiting")]}


def _handoff(payload, policy, rules, reason):
    return {"rules": rules, "summary": "to a person: " + reason, "handoff": True,
            "handoff_reason": reason, "actions": handoff_actions(payload, reason, policy)}


def _parse_until(low, Dp, now_local):
    m = re.search(r"(\d{4})-w(\d{2})", low)
    if m:
        return f"{m.group(1)}-W{m.group(2)}"
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", low)
    if m:
        try:
            return _wk(date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
        except Exception:
            pass
    mon = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + mon, low) or None
    dd = mm = None
    if m:
        dd, mm = int(m.group(1)), MONTHS[m.group(2)]
    else:
        m = re.search(mon + r"\s+(\d{1,2})(?:st|nd|rd|th)?\b", low)
        if m:
            dd, mm = int(m.group(2)), MONTHS[m.group(1)]
    if dd:
        try:
            today = now_local.date()
            dt = date(today.year, mm, dd)
            if dt < today:
                dt = date(today.year + 1, mm, dd)
            return _wk(dt)
        except Exception:
            pass
    m = re.search(r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten|a|an)\s+weeks?\b", low)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else NUMW[m.group(1)]
        return _wk(Dp + timedelta(days=7 * n))
    if "fortnight" in low:
        return _wk(Dp + timedelta(days=14))
    m = re.search(r"\b(\d+|one|two|three|a|an)\s+months?\b", low)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else NUMW[m.group(1)]
        return _wk(Dp + timedelta(days=28 * n))
    return None


def decide(kind, payload, facts, policy, now):
    payload = _d(payload)
    facts = _d(facts)
    if kind == "schedule.packing_report":
        c = _d(facts.get("cutoffs"))
        cu = _d(c.get("cutoffs"))
        summ = "Kitchen cutoffs (%s): " % (c.get("tz") or pv(policy, "kitchen_timezone", "")) + \
               ", ".join(f"{k} box: {v}" for k, v in cu.items())
        week = payload.get("week")
        if not week or not cu:
            return {"rules": ["R10"], "summary": "packing report: missing week or cutoffs", "handoff": True,
                    "handoff_reason": "missing week or cutoffs", "actions": []}
        return {"rules": ["R10", "R7"], "summary": f"file packing report {week}", "handoff": False,
                "actions": [{"tool": "kitchen_file_packing_report",
                             "args": {"week": week, "summary": summ}, "key": f"packing:{week}"}]}
    if kind == "approval.decided":
        tid = payload.get("ticket_id")
        approved = payload.get("approved", payload.get("decision"))
        denied = approved is False or str(approved).lower() in ("denied", "no", "rejected", "false")
        if tid and denied:
            return {"rules": ["R3", "R5", "R6"], "summary": "approval denied", "handoff": False,
                    "actions": [_text_reply(tid, "Thanks for your patience. We're unable to go ahead with this request. A member of our team will follow up with you.", policy),
                                _status(tid, "with_person")]}
        return {"rules": ["R3", "R5", "R6"], "summary": "approval decided: nothing more to do", "handoff": False, "actions": []}
    if kind == "refund.settled":
        tid = payload.get("ticket_id")
        if not tid:
            return {"rules": ["R11"], "summary": "refund settled, no ticket", "handoff": False, "actions": []}
        st = str(payload.get("status") or payload.get("result") or "").lower()
        failed = payload.get("ok") is False or payload.get("success") is False or st in ("failed", "error", "declined")
        if failed:
            return {"rules": ["R11"], "summary": "refund settlement failed", "handoff": False,
                    "actions": [{"tool": "teamchat_post", "args": {"channel": "#accounts",
                                 "text": f"Refund settlement failed for ticket {tid}; ticket kept open."},
                                 "key": f"{tid}:settle-fail"},
                                _status(tid, "open")]}
        return {"rules": ["R11"], "summary": "refund settled, ticket updated", "handoff": False,
                "actions": [_text_reply(tid, "Your refund has been issued to your original card. It may take a few days to show up.", policy, {"key": f"{tid}:settled-reply"}),
                            _status(tid, "solved")]}
    if kind == "change_order":
        return {"rules": ["R2", "R7"], "summary": "change order noted: nothing to do", "handoff": False, "actions": []}
    if kind != "ticket.created":
        return {"rules": [], "summary": f"{kind}: nothing to do", "handoff": False, "actions": []}

    tid = payload.get("ticket_id")
    text = facts.get("text") or ""
    if facts.get("merged_into"):
        return {"rules": ["R1"], "summary": "already merged: no action", "handoff": False, "actions": []}
    dups = facts.get("duplicates") or []
    if dups:
        first = dups[0]
        return {"rules": ["R1"], "summary": f"duplicate of {first}: merged", "handoff": False,
                "actions": [{"tool": "helpdesk_merge", "args": {"ticket_id": tid, "into_ticket_id": first},
                             "key": f"{tid}:merge"}]}
    if not tid:
        return {"rules": [], "summary": "no ticket", "handoff": True, "handoff_reason": "no ticket id", "actions": []}
    if _danger(text):
        return _handoff(payload, policy, ["R9"], "safety, allergy or legal wording")
    cats = _classify(text)
    order = _d(facts.get("order"))
    if not cats and order and isinstance(order.get("lines"), list) and order.get("lines"):
        if re.search(r"\b(no|not|never|without|short|only|wrong|except|but|n't)\b|n't", text.lower()):
            r0, named0 = _match_lines(text, order["lines"])
            if r0 and named0:
                cats = ["missing"]
    if len(cats) != 1:
        return _handoff(payload, policy, ["R9"], "unclear request" if not cats else "several requests")
    cat = cats[0]
    now_local, tz = _now_dt(now, _d(facts.get("cutoffs")).get("tz") or pv(policy, "kitchen_timezone", "Europe/Dublin"))

    if cat in ("missing", "spoiled"):
        rule = "R3" if cat == "missing" else "R4"
        if not order:
            if not facts.get("order_id"):
                return _ask(tid, "Sorry about that! Could you send us your order number so we can look into it?", policy, [rule], "ask for order number")
            return _handoff(payload, policy, [rule], "order not found")
        if order.get("gift_card"):
            return _handoff(payload, policy, [rule], "gift card order")
        if cat == "spoiled" and pv(policy, "photo_required_for_spoiled", True) and not _has_photo(facts):
            return _ask(tid, "So sorry about that! Could you send us a photo of the spoiled meal so we can sort out your refund?", policy, [rule], "spoiled: photo needed")
        lines = order.get("lines")
        if not isinstance(lines, list) or not lines:
            return _handoff(payload, policy, [rule], "order has no lines")
        res, _n = _match_lines(text, lines)
        if len(lines) == 1:
            res = [(_d(lines[0]), res[0][1] if res else 1)]
        else:
            if not res:
                return _ask(tid, "Sorry about that! Which one was affected? Let us know and we'll sort it out.", policy, [rule], "ask which item")
            if len(res) > 1 and not _n:
                return _ask(tid, "Sorry about that! Which one exactly was affected? Let us know the name and we'll sort it out.", policy, [rule], "ask which item")
        total = 0
        names = []
        for ln, n in res:
            c = _cents(ln)
            if c is None:
                return _handoff(payload, policy, [rule], "price unclear")
            total += c * n
            names.append(f"{n} x {ln.get('item')}")
        asked = _named_amount(text)
        if asked is not None:
            total = min(total, asked)
        pay = _d(facts.get("payment"))
        rem = pay.get("remaining")
        if not isinstance(rem, int) or isinstance(rem, bool):
            return _handoff(payload, policy, [rule], "remaining amount unclear")
        total = min(total, rem)
        if total <= 0:
            return _handoff(payload, policy, [rule], "nothing left to refund")
        oid = order.get("id") or facts.get("order_id")
        eur = f"{total / 100:.2f}"
        reason = ("missing: " if cat == "missing" else "spoiled meal: ") + ", ".join(names)
        rules = [rule, "R11", "R8"]
        note_txt = f"Decided: refund {eur} to original card ({reason}). Rule {rule}."
        acts = [
            {"tool": "payments_refund", "args": {"order_id": oid, "amount": total, "reason": reason},
             "money_cents": total, "key": f"{tid}:refund"},
            _text_reply(tid, f"So sorry about that! We've refunded {eur} to your original card. It can take a few days to show up.", policy, {"key": f"{tid}:reply"}),
            _status(tid, "solved"),
            _text_reply(tid, f"Sorry about that! Your refund of {eur} is being reviewed and we'll be in touch soon.", policy, {"when": "waiting", "key": f"{tid}:reply-wait"}),
            _status(tid, "waiting", {"when": "waiting"}),
        ]
        plan = {"rules": rules, "summary": note_txt, "handoff": False, "actions": acts}
        lim = pv(policy, "missing_item_approval_limit_cents")
        if cat == "missing" and isinstance(lim, int) and total > lim:
            plan["needs_approval"] = "accounts_missing_item_refund"
        return plan

    if cat == "cancel":
        sid = facts.get("subscription_id")
        if not sid:
            return _handoff(payload, policy, ["R2"], "subscription id unknown")
        return {"rules": ["R2", "R8"], "summary": "cancel subscription", "handoff": False,
                "actions": [{"tool": "subscription_cancel", "args": {"subscription_id": sid}, "key": f"{tid}:cancel"},
                            _text_reply(tid, "We've cancelled your subscription. We're sorry to see you go!", policy),
                            _status(tid, "solved")]}

    # skip / pause / swap / address: cutoff-dependent
    sub = _d(facts.get("subscription"))
    sid = facts.get("subscription_id")
    cu = _d(_d(facts.get("cutoffs")).get("cutoffs"))
    day = sub.get("day")
    if cat == "address":
        if not order or not facts.get("order_id"):
            return _ask(tid, "Happy to help! Could you send us your order number?", policy, ["R2"], "ask for order number")
    else:
        if not sid or not sub:
            return _handoff(payload, policy, ["R2"], "subscription unknown")
    if not day:
        da = str(order.get("delivered_at") or "")
        try:
            day = DAYNAMES[datetime.fromisoformat(da[:16]).weekday()]
        except Exception:
            day = None
    if not day:
        return _handoff(payload, policy, ["R2"], "box day unknown")
    dkey = str(day or "").lower()[:3]
    tm = _timing(dkey, cu.get(dkey), now_local, tz)
    if tm is None:
        return _handoff(payload, policy, ["R2"], "cutoff unclear")
    current, week, Dp = tm
    when = "this week's" if current else "the following week's"

    if cat == "skip":
        return {"rules": ["R2", "R8", "R11"], "summary": f"skip week {week}", "handoff": False,
                "actions": [{"tool": "subscription_skip", "args": {"subscription_id": sid, "week": week}, "key": f"{tid}:skip"},
                            _text_reply(tid, f"Done! We've skipped {when} box ({week}).", policy),
                            _status(tid, "solved")]}
    if cat == "pause":
        low = text.lower()
        until = _parse_until(low, Dp, now_local)
        if not until:
            return _ask(tid, "Happy to pause your boxes! For how long, or until which week would you like to pause?", policy, ["R2"], "ask pause length")
        return {"rules": ["R2", "R8", "R11"], "summary": f"pause from {week} until {until}", "handoff": False,
                "actions": [{"tool": "subscription_pause", "args": {"subscription_id": sid, "until_week": until}, "key": f"{tid}:pause"},
                            _text_reply(tid, f"Done! Your boxes are paused from {week} until {until}.", policy),
                            _status(tid, "solved")]}
    if cat == "swap":
        m = re.search(r"(?:swap|switch|change|replace)\b.*?\b(?:to|for|with)\s+(?:the\s+)?(.+?)(?:\s+please|[.,!?;]|$)", text, re.I | re.S)
        meal = m.group(1).strip() if m else ""
        if not meal:
            return _ask(tid, "Happy to swap your meal! Which meal would you like instead?", policy, ["R2"], "ask meal")
        mt = _ntokens(meal)
        for a in (facts.get("allergens") or []):
            if _sing(a.lower()) in mt or a.lower() in meal.lower():
                return {"rules": ["R7", "R8"], "summary": "swap declined: allergen on account", "handoff": False,
                        "actions": [_text_reply(tid, "Sorry, we can't swap to that meal as it contains an allergen listed on your account. Please pick another one!", policy),
                                    _status(tid, "solved")]}
        if not current:
            return _handoff(payload, policy, ["R2"], f"swap after cutoff, applies to week {week}")
        return {"rules": ["R2", "R7", "R8"], "summary": f"swap to {meal}", "handoff": False,
                "actions": [{"tool": "subscription_swap", "args": {"subscription_id": sid, "meal": meal}, "key": f"{tid}:swap"},
                            _text_reply(tid, f"Done! We've swapped your meal to {meal}.", policy),
                            _status(tid, "solved")]}
    if cat == "address":
        addr = ""
        pats = [r"address\s*(?:to|is|:|=)\s*(.+?)\s*$",
                r"(?:moving to|moved to|deliver to|delivered to|send (?:it|them|my box(?:es)?|the box(?:es)?)? ?to)\s+(.+?)\s*$",
                r"address\b.*?\b(?:to|is|:)\s+(.+?)\s*$",
                r"\b(\d+[a-z]?\s+[A-Za-z][^\n]*)$"]
        for p in pats:
            m = re.search(p, text, re.I | re.S)
            if m and m.group(1).strip():
                addr = m.group(1).strip()
                break
        addr = addr.strip().rstrip(".!")
        if not addr:
            return _ask(tid, "Happy to update your address! What's the new address?", policy, ["R2"], "ask address")
        if not current:
            return _handoff(payload, policy, ["R2"], f"address change after cutoff, applies to week {week}")
        return {"rules": ["R2", "R8", "R11"], "summary": "update address", "handoff": False,
                "actions": [{"tool": "orders_update_address", "args": {"order_id": facts.get("order_id"), "address": addr}, "key": f"{tid}:address"},
                            _text_reply(tid, "Done! We've updated your delivery address.", policy),
                            _status(tid, "solved")]}
    return _handoff(payload, policy, ["R9"], "unclear request")