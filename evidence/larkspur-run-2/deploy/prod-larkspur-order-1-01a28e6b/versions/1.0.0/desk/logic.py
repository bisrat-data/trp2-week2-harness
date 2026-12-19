"""Larkspur Pantry box desk: what to read and what to decide. All I/O beyond reads belongs to the frame."""
import re
from datetime import date, datetime, timedelta, timezone

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
NUMS = {"a": 1, "an": 1, "one": 1, "another": 1, "two": 2, "both": 2, "couple": 2, "pair": 2, "three": 3,
        "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
SIGN = "Larkspur Pantry Customer Care"
MONEY = {"missing", "spoiled"}

# Names that mean the same allergen (singular forms).
ALLERGEN_FAMILIES = [
    {"nut", "treenut", "almond", "cashew", "hazelnut", "walnut", "pecan", "pistachio", "macadamia"},
    {"peanut", "groundnut"},
    {"milk", "dairy", "lactose", "cheese", "butter", "cream", "yoghurt", "yogurt"},
    {"gluten", "wheat", "barley", "rye", "oat", "spelt"},
    {"shellfish", "crustacean", "mollusc", "mollusk", "prawn", "shrimp", "crab", "lobster", "mussel"},
    {"fish", "salmon", "cod", "tuna", "anchovy", "haddock"},
    {"soy", "soya", "soybean", "tofu"},
    {"sesame", "tahini"},
]
ALLERGEN_NOISE = {"and", "or", "of", "free", "contain", "may", "trace", "allergy", "product", "tree", "seed", "no"}

NOT_FOOD = (r"(?!\s+(?:an?\s+|any\s+|my\s+|the\s+)?(?:reply|answer|response|email|confirmation|refund|credit|"
            r"invoice|receipt|code)\b)")
MISSING = re.compile(
    r"\bmissing\b" + NOT_FOOD +
    r"|\b(?:didnt|did not) (?:arrive|come|turn up|show up)\b"
    r"|\b(?:didnt|did not|never|havent|have not) (?:get|got|receive|received)\b" + NOT_FOOD +
    r"|\bnever (?:arrived|came|turned up|showed up)\b|\bnothing (?:arrived|came)\b"
    r"|\b(?:arrived|came) without\b|\bleft out\b|\bno sign of\b"
    r"|\b(?:wasnt|werent|isnt|arent|not) (?:in (?:the|my|our) (?:box|bag|order|delivery)|in it|there|included|delivered)\b")
SPOILED = re.compile(
    r"\bspoil\w*|\bmou?ld\w*|\brotten\b|\brancid\b|\bslimy\b|\binedible\b|\bsour\b|\bsmell\w*|\bsmelt\b"
    r"|\b(?:was|were|is|are|gone|went|tasted|completely|totally) (?:off|bad)\b|\bexpired\b|\bout of date\b")
FINE = re.compile(r"\b(?:fine|ok|okay|good|great|lovely|perfect|delicious|arrived|came|got|received)\b")
ORDERED = re.compile(r"\b(?:ordered|order had|paid for|bought|supposed|expected|expecting)\b")
ALL = re.compile(r"\beverything\b(?! else)|\ball (?:of )?(?:the |my |our )?(?:items|meals|food|it|them)\b"
                 r"|\b(?:whole|entire) (?:box|order|delivery)\b|\bnothing (?:arrived|came)\b"
                 r"|\b(?:box|order|delivery) (?:has |have )?(?:never|didnt|did not) (?:arrived?|came|come|turn\w* up|show\w* up)\b")
HEALTH = re.compile(r"\bfood poisoning\b|\bpoisoned\b|\bhospital\b|\ballergic reaction\b|\banaphyla\w*")
NEGATED = re.compile(
    r"\b(?:dont|do not|not|never|no need to|rather than|instead of)\s+"
    r"(?:(?:want|wanting|need|wish|to|you|be|it|really|actually|please|the|my)\s+){0,4}"
    r"(?:skip|paus|cancel|swap|switch|spoil|mould|rotten)\w*|\bnothing (?:is |was |were )?(?:missing|spoiled)\b")
FOLLOW_UP = re.compile(r"\bfollow\w*|\bchas\w*|\bupdate\b|\bnews\b|\bagain\b|\bstill\b|\bduplicate\b|\bsame\b"
                       r"|\bsent\b|\bmessage\b|\bheard\b|\bearlier\b|\bprevious\b|\bwrote\b|\bemailed\b")
ADDRESS = re.compile(
    r"\b(?:chang|updat|new|different|correct)\w*[^.!?]{0,40}\baddress\b"
    r"|\baddress\b[^.!?]{0,40}(?:\bchang|\bupdat|\bto\b|\bshould be\b|\bis now\b)"
    r"|\bdeliver[^.!?]{0,30} to \d|\bmov(?:ed|ing) (?:house|home|to)\b")
CUTOFF_Q = re.compile(
    r"(?:^|[.!?\n,]\s*)(?:when|what time|how late|by when|until when|what is the (?:latest|cut|deadline))\b[^.!?\n]*"
    r"(?:chang|skip|paus|swap|cancel|cut ?-?off|deadline)")
FILL = set("""the a an my our your this that these those one two three four five six both of some was were is are
be been and or but with without in on from for to it its i we you he she they had has have not no never didnt
did arrived came come arrive missing spoiled mouldy moldy rotten off bad gone went smelled smells sour again
please also box order portion meal item wasnt werent isnt there at all when got get received into instead swap
switch change next week just only same another more because as so if hi hello thanks completely totally
today yesterday tuesday thursday saturday""".split())

SWAP_WORDS = {"swap", "switch", "change", "exchange", "replace", "swapping", "switching", "changing",
              "exchanging", "replacing"}
WISH_WORDS = ("get", "have", "want", "like", "love", "prefer", "try")
PART_WORDS = {"one", "some", "portion", "portions", "serving", "servings"}
BEFORE_MEAL = PART_WORDS | {"the", "a", "an", "my", "our", "your", "that", "this", "next", "weeks"}


# ---------- small helpers ----------

def _pol(policy, key, default=None):
    v = (policy or {}).get(key, default)
    if isinstance(v, dict) and "value" in v:
        v = v["value"]
    return v


def _unwrap(ans, *keys):
    if not isinstance(ans, dict):
        return {}
    for k in keys:
        inner = ans.get(k)
        if isinstance(inner, dict):
            inner = dict(inner)
            if "_text" not in inner and ans.get("_text"):
                inner["_text"] = ans["_text"]
            return inner
    return {} if ans.get("error") else ans


def _ids(ans, *keys):
    if isinstance(ans, dict):
        ans = next((ans[k] for k in keys if isinstance(ans.get(k), list)), [])
    out = []
    for x in ans if isinstance(ans, list) else []:
        x = x.get("id") if isinstance(x, dict) else x
        if x and str(x) not in out:
            out.append(str(x))
    return out


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _text_of(d):
    if not isinstance(d, dict):
        return ""
    t = d.get("_text")
    if isinstance(t, str) and t:
        return t
    return "\n".join(str(d[k]) for k in ("subject", "text") if d.get(k))


def _low(text):
    return (text or "").replace("\u2019", "'").replace("'", "").lower()


def _ticket_id(payload):
    p = payload or {}
    t = p.get("ticket")
    return p.get("ticket_id") or (t.get("id") if isinstance(t, dict) else None)


def _has_photo(ticket):
    for a in (ticket or {}).get("attachments") or []:
        s = str(a).lower()
        if not a or re.search(r"\.(?:pdf|docx?|txt|csv|zip|mp3|wav)\b|application/|text/|audio/", s):
            continue
        return True
    return False


def _money(cents, cur):
    return f"{cents // 100}.{cents % 100:02d} {cur or ''}".strip()


# ---------- time ----------

def _parse_dt(v):
    if isinstance(v, datetime):
        dt = v
    elif isinstance(v, (int, float)) and not isinstance(v, bool):
        dt = datetime.fromtimestamp(v, timezone.utc)
    elif isinstance(v, str) and v.strip():
        try:
            dt = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _local(dt, tz):
    """Local wall-clock time, without tzinfo."""
    try:
        from zoneinfo import ZoneInfo
        return dt.astimezone(ZoneInfo(tz)).replace(tzinfo=None)
    except Exception:
        # No time zone data on the machine: Irish time by its own rule (last Sundays of March and October).
        u = dt.astimezone(timezone.utc).replace(tzinfo=None)

        def last_sunday(month):
            d = datetime(u.year, month, 31, 1)
            return d - timedelta(days=(d.weekday() + 1) % 7)
        return u + timedelta(hours=1 if last_sunday(3) <= u < last_sunday(10) else 0)


def _asked_at(now, facts, *sources):
    """When the customer asked: a change is judged by the time it was written, not by the time we read it.
    A time without a zone is local (kitchen) time. Falls back to now."""
    tz = (facts.get("kitchen") or {}).get("tz") or "Europe/Dublin"
    for src in sources:
        if not isinstance(src, dict):
            continue
        for key in ("created_at", "requested_at", "received_at"):
            v = src.get(key)
            dt = _parse_dt(v)
            if dt is None:
                continue
            if isinstance(v, str) and datetime.fromisoformat(v.strip().replace("Z", "+00:00")).tzinfo is None:
                dt -= _local(dt, tz) - dt.replace(tzinfo=None)
            return dt
    return now


def _cutoff(day, facts, policy):
    """(weekday, hour, minute, tz, words) of a delivery day's cutoff, or None."""
    kitchen = facts.get("kitchen") or {}
    tz = kitchen.get("tz") or "Europe/Dublin"
    said = _pol(policy, f"cutoff_{day}_box")
    if not isinstance(said, str):
        cuts = kitchen.get("cutoffs") if isinstance(kitchen.get("cutoffs"), dict) else {}
        c = next((v for k, v in cuts.items() if str(k).lower() == day and isinstance(v, dict)), {})
        said = f"{c.get('day')} {c.get('time')}"
    m = re.match(r"\s*([A-Za-z]+)\s+(\d{1,2}):(\d\d)(?:\s+(\S+))?", said)
    if not m or m.group(1).lower() not in DAYS:
        return None
    return (DAYS.index(m.group(1).lower()), int(m.group(2)), int(m.group(3)), m.group(4) or tz,
            f"{m.group(1).capitalize()} {m.group(2)}:{m.group(3)}")


def _box(day, facts, policy, now):
    """The next box of a delivery day and the first box that can still be changed."""
    day = str(day or "").strip().lower()
    dt = _parse_dt(now)
    if day not in DAYS or dt is None:
        return None
    cut = _cutoff(day, facts, policy)
    if not cut:
        return None
    local = _local(dt, cut[3])
    wd = DAYS.index(day)
    nxt = local.date() + timedelta(days=(wd - local.weekday()) % 7)
    back = (wd - cut[0]) % 7 or 7
    closes = datetime(nxt.year, nxt.month, nxt.day, cut[1], cut[2]) - timedelta(days=back)
    locked = local >= closes
    return {"wd": wd, "today": local.date(), "next": nxt, "locked": locked,
            "open": nxt + timedelta(days=7) if locked else nxt, "cutoff": cut[4]}


def _week(d):
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def _nice(d):
    return f"{DAYS[d.weekday()].capitalize()} {d.day} {d.strftime('%B')}"


def _in_week(d, wd):
    return d - timedelta(days=d.weekday()) + timedelta(days=wd)


def _find_date(low, today, month_only=False):
    try:
        m = re.search(r"\b(\d{4})-?w(\d{1,2})\b", low)
        if m:
            return date.fromisocalendar(int(m.group(1)), int(m.group(2)), 1)
        m = re.search(r"\b(\d{4})-(\d\d)-(\d\d)\b", low)
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        mon = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
        d = mo = None
        whole_month = False
        m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?(?: of)? " + mon + r"\b", low)
        if m:
            d, mo = int(m.group(1)), m.group(2)
        else:
            m = re.search(r"\b" + mon + r" (\d{1,2})(?:st|nd|rd|th)?\b", low)
            if m:
                d, mo = int(m.group(2)), m.group(1)
            elif month_only:
                m = re.search(r"\b" + mon + r"\b", low)
                if m:
                    d, mo, whole_month = 1, m.group(1), True
        if mo:
            x = date(today.year, MONTHS.index(mo) + 1, d)
            if (today - x).days > 180:
                x = date(today.year + 1, x.month, d)
            if whole_month and re.search(r"\bend of\b", low):
                x = (x + timedelta(days=31)).replace(day=1)
            return x
    except ValueError:
        return None
    return None


def _wanted(low, box):
    """The delivery the customer means; the next one when they do not say."""
    d = _find_date(low, box["today"])
    if d:
        return _in_week(d, box["wd"])
    this = _in_week(box["today"], box["wd"])
    if "week after next" in low:
        return this + timedelta(days=14)
    if re.search(r"\bnext weeks?\b", low):
        return this + timedelta(days=7)
    return box["next"]


def _number(word):
    if word in NUMS:
        return NUMS[word]
    m = re.fullmatch(r"(\d{1,2})x?", word or "")
    return int(m.group(1)) if m else None


# ---------- matching item names ----------

def _sing(w):
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and re.search(r"(?:oes|shes|ches|xes|sses)$", w):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def _tokens(s):
    s = _low(s).replace("&", " and ").replace("-", " ")
    return re.findall(r"\w+|[,;:()]", s)


def _groups(items):
    """Items of the same name together: [{name, raw, key, entries}]."""
    out = {}
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict) or not it.get("name"):
            continue
        raw = [w for w in _tokens(str(it["name"])) if re.match(r"\w", w)]
        key = tuple(sorted(_sing(w) for w in raw))
        if not key:
            continue
        g = out.setdefault(key, {"name": str(it["name"]), "raw": raw, "key": key, "entries": []})
        q = it.get("quantity", it.get("qty", 1))
        g["entries"].extend([it] * (q if _is_int(q) and q > 0 else 1))
    return list(out.values())


def _mentions(toks, groups):
    sing = [_sing(w) for w in toks]
    used = [False] * len(toks)
    found = []

    def add(gi, a, b):
        for i in range(a, b):
            used[i] = True
        raw = groups[gi]["raw"]
        plural = any(_sing(w) != w and w not in raw for w in toks[a:b])
        n, i = None, a - 1
        while i >= 0:
            if _number(toks[i]) is not None:
                n = _number(toks[i])
                break
            if toks[i] not in ("of", "the", "my", "our", "your", "these", "those", "x", "missing", "spoiled",
                               "mouldy", "portion", "portions"):
                break
            i -= 1
        if n is None and b < len(toks):
            m = re.fullmatch(r"x(\d{1,2})", toks[b])
            n = int(m.group(1)) if m else None
        found.append({"g": gi, "a": a, "b": b, "n": n, "plural": plural})

    for gi in sorted(range(len(groups)), key=lambda i: -len(groups[i]["key"])):
        size = len(groups[gi]["key"])
        for a in range(len(toks) - size + 1):
            if not any(used[a:a + size]) and tuple(sorted(sing[a:a + size])) == groups[gi]["key"]:
                add(gi, a, a + size)
    # Part of a name ("the curry"), only when one item has that word and the words around it are plain ones.
    a = 0
    while a < len(toks):
        owners = [i for i, g in enumerate(groups) if sing[a] in g["key"]]
        if used[a] or toks[a] in FILL or len(sing[a]) < 3 or not owners:
            a += 1
            continue
        b, fit = a + 1, set(owners)
        while b < len(toks) and not used[b] and toks[b] not in FILL:
            more = fit & {i for i, g in enumerate(groups) if sing[b] in g["key"]}
            if not more:
                break
            fit, b = more, b + 1

        def plain(i):
            return (i < 0 or i >= len(toks) or used[i] or toks[i] in FILL or not re.match(r"\w", toks[i])
                    or _number(toks[i]) is not None)
        if len(fit) == 1 and plain(a - 1) and plain(b):
            add(next(iter(fit)), a, b)
        a = b
    return sorted(found, key=lambda m: m["a"])


def _claims(text, groups, classes):
    """Which items are missing and which are spoiled: ({class: {group: count}}, unclear)."""
    got = {c: {} for c in classes}
    context, fine = set(), set()

    def put(cls, items):
        for m in items:
            have = len(groups[m["g"]]["entries"])
            n = m["n"] if m["n"] is not None else (have if m["plural"] else 1)
            got[cls][m["g"]] = max(n, got[cls].get(m["g"], 0))

    unclear = False
    for sentence in re.split(r"[.!?\n]+", NEGATED.sub(" ", _low(text))):
        toks = _tokens(sentence)
        ments = _mentions(toks, groups)
        inside = {i for m in ments for i in range(m["a"], m["b"])}
        clauses, start, sep = [], 0, ""
        for i, w in enumerate(toks + [";"]):
            if i == len(toks) or (i not in inside and w in (",", ";", "and", "but", "while", "however", "though")):
                clauses.append((sep, start, i))
                start, sep = i + 1, w
        pending, last = [], None
        for sep, a, b in clauses:
            if sep in ("but", "while", "however", "though") and pending:
                if last in got:
                    put(last, pending)
                else:
                    context.update(m["g"] for m in pending)
                pending = []
            words = " ".join(toks[a:b])
            here = [m for m in ments if a <= m["a"] < b]
            hit = [c for c, rx in (("missing", MISSING), ("spoiled", SPOILED)) if c in got and rx.search(words)]
            if len(hit) == 2:
                unclear = True
            elif hit:
                if here or pending:
                    put(hit[0], pending + here)
                elif ALL.search(words):
                    for gi, g in enumerate(groups):
                        got[hit[0]][gi] = len(g["entries"])
                pending, last = [], hit[0]
            elif ORDERED.search(words):
                context.update(m["g"] for m in here)
                last = "ordered"
            elif FINE.search(words):
                fine.update(m["g"] for m in pending + here)
                pending, last = [], None
            elif last == "ordered":
                context.update(m["g"] for m in here)
            else:
                pending += here
        if pending:
            if last in got:
                put(last, pending)
            else:
                context.update(m["g"] for m in pending)
    empty = [c for c in got if not got[c]]
    if len(empty) == len(got) == 1:
        left = context - fine
        if len(left) == 1:
            got[empty[0]][next(iter(left))] = 1
        elif len(groups) == 1:
            got[empty[0]][0] = 1
    if len(got) == 2 and set(got["missing"]) & set(got["spoiled"]):
        unclear = True
    return got, unclear


# ---------- what the customer wants ----------

def _detect(text, meals):
    low = NEGATED.sub(" ", _low(text))
    found = set()
    if CUTOFF_Q.search(_low(text)):
        return {"cutoff"}
    if MISSING.search(low):
        found.add("missing")
    if SPOILED.search(low):
        found.add("spoiled")
    if re.search(r"\bskip", low) or (
            re.search(r"\bno box\b|\bdont (?:need|want|send)[^.!?]{0,30}\b(?:box|delivery)\b", low)
            and not re.search(r"\bany ?more\b|\blonger\b|\bever\b", low)):
        found.add("skip")
    if re.search(r"\bpaus|\bon hold\b", low):
        found.add("pause")
    if re.search(r"\bcancel", low):
        one_week = re.search(r"\b(?:this|next) weeks?\b", low)
        found.add("skip" if one_week and "subscription" not in low else "cancel")
    if ADDRESS.search(low):
        found.add("address")
    if re.search(r"\bswap|\bswitch", low):
        found.add("swap")
    elif not found and re.search(r"\bchang|\bexchang|\breplac|\binstead\b", low) and _mentions(_tokens(low), meals):
        found.add("swap")
    if not found and re.search(r"\bcut ?-?off\b|\bdeadline\b|\b48[ -]?hours?\b", low):
        found.add("cutoff")
    return found


def _new_address(text):
    t = (text or "").replace("\u2019", "'")
    for p in (r"\bshould be:?\s+(.+)",
              r"\bnew address(?:\s+is(?:\s+now)?|\s*:)\s*(.+)",
              r"\baddress\b[^.!?\n]*?\bto:?\s+(.+)",
              r"\baddress is(?: now)?\s+(\d.+)",
              r"\baddress\b[^.!?]{0,40}:\s*(.+)",
              r"\bdeliver[^.!?\n]*?\bto:?\s+(.+)",
              r"\bmov(?:ed|ing) to:?\s+(.+)"):
        for m in re.finditer(p, t, re.I | re.S):
            s = re.split(r"\n\s*\n|[!?]", m.group(1).strip())[0]
            s = re.split(r"(?<!\bSt)(?<!\bRd)(?<!\bAve)(?<!\bApt)(?<!\bCo)(?<!\bNo)(?<!\bDr)(?<!\bMt)\.(?:\s+|$)", s)[0]
            lines = [x.strip(" ,") for x in s.split("\n") if x.strip(" ,")]
            if not lines:
                continue
            s = lines[0] if "," in lines[0] else ", ".join(lines)
            s = re.sub(r"[\s,\-]*\b(?:please|thanks|thank you|cheers|regards|from now on|from next|"
                       r"for (?:this|next|my|the|all)|starting|instead|before|if (?:possible|that)|as of|asap|"
                       r"and (?:please|also|skip|swap|pause|cancel|can|could|i))\b.*$", "", s, flags=re.I | re.S)
            s = s.strip(" ,.;:\"'")
            if len(s) >= 8 and re.search(r"\d|,", s):
                return s
    return None


# ---------- the cases ----------

def _result():
    return {"outs": set(), "actions": [], "say": [], "rules": [], "claims": set(), "reason": ""}


def _add(r, out, rule, say="", actions=(), reason=""):
    r["outs"].add(out)
    if rule and rule not in r["rules"]:
        r["rules"].append(rule)
    if say:
        r["say"].append(say)
    r["actions"].extend(actions)
    if reason:
        r["reason"] = (r["reason"] + "; " + reason).strip("; ")


def _do_money(r, text, photo, classes, facts, policy, ref):
    rule_of = {"missing": "R2", "spoiled": "R3"}
    first_rule = rule_of[sorted(classes)[0]]
    order, pay = facts.get("order") or {}, facts.get("payments") or {}
    if not order:
        if len(facts.get("order_choices") or []) > 1:
            return _add(r, "ask", first_rule, "Which order is this about? Please send us the order number.")
        return _add(r, "handoff", first_rule, reason="no order found for this ticket")
    oid = order.get("id") or facts.get("order_id")
    groups = _groups(order.get("items"))
    if not groups:
        return _add(r, "handoff", first_rule, reason="the order shows no items")
    got, unclear = _claims(text, groups, classes)
    if unclear:
        return _add(r, "handoff", first_rule, reason="unclear which items are missing and which are spoiled")
    remaining = pay.get("remaining")
    if not oid or not _is_int(remaining):
        return _add(r, "handoff", first_rule, reason="the remaining amount of the order is not known")
    cur = pay.get("currency") or order.get("currency")
    for cls in sorted(classes):
        rule, items = rule_of[cls], got[cls]
        need_photo = cls == "spoiled" and _pol(policy, "spoiled_item_requires_photo", True) and not photo
        if not items:
            extra = " Please also send a photo of it." if need_photo else ""
            _add(r, "ask", rule, f"Which meal was {cls}? Your order has: "
                 + ", ".join(g["name"] for g in groups) + "." + extra)
            continue
        names = ", ".join((f"{n} x " if n > 1 else "") + groups[gi]["name"] for gi, n in sorted(items.items()))
        if need_photo:
            _add(r, "ask", rule, f"We are sorry about the spoiled food ({names}). Please send us a photo of it; "
                 "with a photo we can give store credit for the meal.")
            continue
        amount, bad = 0, ""
        for gi, n in items.items():
            entries = groups[gi]["entries"]
            if n < 1 or n > len(entries):
                bad = f"customer names {n} x {groups[gi]['name']}, the order has {len(entries)}"
                break
            prices = [e.get("price") for e in entries[:n]]
            if not all(_is_int(p) and p > 0 for p in prices):
                bad = f"no price for {groups[gi]['name']}"
                break
            amount += sum(prices)
        if bad:
            _add(r, "handoff", rule, reason=bad)
            continue
        r["claims"].update((cls, groups[gi]["key"]) for gi in items)
        if remaining <= 0:
            _add(r, "decline", rule, f"We cannot pay anything more for {names}: this order has already been "
                 "refunded or credited in full.", reason="nothing remaining on the order")
            continue
        capped = amount > remaining
        amount = min(amount, remaining)
        remaining -= amount
        remedy = _pol(policy, "spoiled_item_remedy" if cls == "spoiled" else "missing_item_remedy",
                      "store_credit" if cls == "spoiled" else "card_refund")
        credit = remedy == "store_credit"
        note = " This is the amount still remaining on the order." if capped else ""
        say = (f"We are sorry about the {cls} food ({names}). "
               + (f"We have given you {_money(amount, cur)} in store credit for it." if credit else
                  f"We have started a refund of {_money(amount, cur)} to the card you paid with; it is complete "
                  "once the payment provider has settled it.") + note)
        _add(r, "act", rule, say, [{
            "tool": "payments_issue_credit" if credit else "payments_refund",
            "args": {"order_id": oid, "amount": amount, "reason": f"{cls} item: {names} ({ref}, {rule})"},
            "money_cents": amount, "key": f"{cls}-{'credit' if credit else 'refund'}"}])


def _late_words(box, wanted):
    if box["locked"] and wanted < box["open"]:
        return (f" The packing cutoff for the {_nice(box['next'])} box ({box['cutoff']} Irish time) has passed, so "
                f"that box comes as planned and the change applies from the following week.")
    return ""


def _same_allergen(a, b):
    """True when two allergen names mean the same thing ("nuts" and "peanuts", "dairy" and "milk")."""
    full_a = {_sing(w) for w in re.findall(r"\w+", _low(str(a)))}
    full_b = {_sing(w) for w in re.findall(r"\w+", _low(str(b)))}
    if full_a and full_a == full_b:
        return True
    wa, wb = full_a - ALLERGEN_NOISE, full_b - ALLERGEN_NOISE
    if wa & wb or any(wa & fam and wb & fam for fam in ALLERGEN_FAMILIES):
        return True
    for x, y in ((full_a, full_b), (full_b, full_a)):
        # Plain "nuts" covers peanuts too; "tree nuts" does not.
        if x & {"peanut", "groundnut"} and "nut" in y and "tree" not in y:
            return True
    return False


def _read_swap(toks, meals, clash):
    """Who goes out and who comes in: (source, target, weak, open_choice, seen, problem)."""
    open_choice = any(w in ("something", "anything", "another", "different", "other", "else") for w in toks)
    source = target = None
    seen, left = set(), []

    def at(i):
        return toks[i] if 0 <= i < len(toks) else ""

    for m in _mentions(toks, meals):
        i = m["a"] - 1
        while i >= 0 and (toks[i] in BEFORE_MEAL or (toks[i] == "of" and at(i - 1) in PART_WORDS)):
            i -= 1
        before, prev = at(i), at(i - 1)
        after, after2 = at(m["b"]), at(m["b"] + 1)
        seen.add(m["g"])
        if before == "of" and prev in ("instead", "rid", "out", "tired", "sick"):
            source = m["g"]
        elif before in ("from", "out", "not", "without") or (before == "than" and prev == "rather"):
            source = m["g"]
        elif before == "for" and prev == "in":
            source = m["g"]  # "swap it in for the X"
        elif before in WISH_WORDS and prev in ("dont", "not", "never", "cant", "cannot", "didnt", "wont"):
            source = m["g"]
        elif before == "have" and prev in ("i", "we") and at(i - 2) not in ("can", "could", "may", "might", "shall"):
            source = m["g"]
        else:
            if after == "in" and (not after2 or not re.match(r"\w", after2) or after2 in ("for", "please", "instead")):
                before = "into"
            elif after == "into" and after2 in ("my", "our", "the", "this", "next"):
                before = "into"
            elif after == "instead" and after2 != "of" and before not in SWAP_WORDS:
                before = "into"
            elif before == "in" and prev not in SWAP_WORDS | {"swapped", "put", "bring", "add", "it", "me"}:
                before = ""  # "there are nuts in the X" is no wish for X
            left.append((m["g"], before, m["b"], at(m["a"] - 1)))
    if len(seen) > 2:
        return source, None, False, open_choice, seen, "unclear which meal to swap into which"

    def pick(*words):
        return [g for g, b, _, _ in left if b in words and g != source]

    others = [g for g, _, _, _ in left if g != source]
    weak = False
    into = pick("in", "into") or pick("to") or pick("for", "with")
    if not into:
        named_out = {g for g, b, _, _ in left if b in SWAP_WORDS}
        if source is None and len(set(others)) == 2 and len(named_out) == 1:
            # "Swap the X, I would like the Y": X goes out, Y comes in.
            source = next(iter(named_out))
            target = next(g for g in others if g != source)
            return source, target, False, open_choice, seen, ""
        into = pick(*WISH_WORDS)
        weak = len(set(into)) > 1
    if into:
        target = into[-1]
    elif source is not None and others:
        target = others[-1]
    elif len(set(others)) == 2:
        target, weak = others[-1], True
    elif others:
        if left[0][1] == ":":
            return source, others[0], False, open_choice, seen, ""
        if clash(meals[others[0]]) and not open_choice and left[0][3] not in ("my", "our"):
            # One meal named, not as the one to take out, and it has a declared allergen: read it as the wish.
            return source, others[0], False, open_choice, seen, ""
        source = others[0]
        rest = re.match(r"(?:for|to|with|into) (?:an? |the |some )?(\w+)", " ".join(toks[left[-1][2]:]))
        if rest and rest.group(1) not in ("something", "anything", "another", "different", "other", "this",
                                          "next", "me", "us", "tuesday", "thursday", "saturday"):
            return source, None, False, open_choice, seen, \
                "the meal asked for is not known, so its allergens cannot be checked"
    elif not seen and re.search(r"\b(?:for|to|with) (?!something|anything|another|a different|this|next)",
                                " ".join(toks).split("swap", 1)[-1]):
        return source, None, False, open_choice, seen, "the meals named in the swap are not known"
    if target is not None and target == source:
        return source, None, False, open_choice, seen, "unclear which meal to swap into which"
    return source, target, weak, open_choice, seen, ""


def _do_swap(r, text, sub, box, given):
    meals = _groups(sub.get("meals"))
    if not isinstance(sub.get("allergens"), list) or not meals:
        return _add(r, "handoff", "R4", reason="allergens or meals of the subscription are not known")
    declared = [a for a in sub["allergens"] if str(a).strip()]

    def clash(g):
        """Declared allergens in the meal; None when the meal's allergens are not known."""
        hits = []
        for e in g["entries"]:
            al = e.get("allergens")
            if not isinstance(al, list):
                return None if declared else []
            hits += [str(a) for a in al if str(a) not in hits and any(_same_allergen(a, d) for d in declared)]
        return hits

    source, weak, open_choice, seen = None, False, False, set()
    if given.get("meal"):
        found = _mentions(_tokens(str(given["meal"])), meals)
        if len(found) != 1:
            return _add(r, "handoff", "R4", reason="the meal asked for is not in the subscription's meals")
        target = found[0]["g"]
    else:
        # Sentence ends stay visible as ";", so words of the next sentence do not blur a meal name.
        marked = re.sub(r"[.!?]+|\n\s*\n", " ; ", text or "")
        toks = [w for w in _tokens(marked) if w != "please"]
        source, target, weak, open_choice, seen, problem = _read_swap(toks, meals, clash)
        if problem:
            return _add(r, "handoff", "R4", reason=problem)
    safe = [i for i, g in enumerate(meals) if i != source and clash(g) == []]
    options = ", ".join(meals[i]["name"] for i in safe if i != target)
    if target is None:
        if source is None:
            return _add(r, "ask", "R4", "Which meal would you like to swap, and which meal would you like instead?")
        if not safe:
            return _add(r, "decline", "R4", "We cannot make this swap: every other meal contains an allergen "
                        "declared on your subscription, or we cannot confirm that it does not.",
                        reason="no safe swap")
        if len(safe) > 1 or not open_choice:
            return _add(r, "ask", "R4", f"Which meal would you like instead of {meals[source]['name']}? "
                        f"These fit the allergens on your subscription: {options}.")
        target = safe[0]
    hit = clash(meals[target])
    name = meals[target]["name"]
    if hit is None:
        return _add(r, "handoff", "R4", reason=f"the allergens of {name} are not known")
    if hit:
        more = f" Meals that fit your subscription: {options}." if options else ""
        return _add(r, "decline", "R4", f"We cannot swap to {name}: it contains {', '.join(hit)}, which is declared "
                    f"as an allergen on your subscription. Your meals stay as they are.{more}",
                    reason=f"{name} contains a declared allergen")
    if weak and source is None:
        risky = [meals[g]["name"] for g in sorted(seen) if g != target and clash(meals[g])]
        if risky:
            return _add(r, "ask", "R4", f"Which meal should come out of your box, and which one would you like instead? "
                        f"We cannot swap to {risky[0]}, because it contains an allergen declared on your subscription.")
    _add(r, "act", "R4", f"We have swapped your meal to {name}, for the box of {_nice(box['open'])}."
         + _late_words(box, box["next"]),
         [{"tool": "subscription_swap", "args": {"subscription_id": sub["id"], "meal": name}, "key": "swap"}])
    r["rules"].append("R1")


def _do_address(r, text, facts, box, given):
    order = facts.get("order") or {}
    oid = order.get("id") or facts.get("order_id")
    if not order or not oid:
        if len(facts.get("order_choices") or []) > 1:
            return _add(r, "ask", "R1", "Which order is the new address for? Please send us the order number.")
        return _add(r, "handoff", "R1", reason="no order found for the address change")
    address = given.get("address") or _new_address(text)
    if not address:
        return _add(r, "ask", "R1", "What is the full new delivery address?")
    if not box:
        return _add(r, "handoff", "R1", reason="the delivery day or its cutoff is not known")
    if box["locked"]:
        # The address tool has no start week: using it now would also change the box that is already closed.
        return _add(r, "later", "R1", f"The packing cutoff for the {_nice(box['next'])} box ({box['cutoff']} Irish "
                    f"time) has passed, so that box still goes to your current address. Your new address "
                    f"({address}) is for the following week, from the box of {_nice(box['open'])}. It is not "
                    "changed yet: we keep your request open until our team has set it.",
                    reason=f"address change after the cutoff, to be set for the box of {_nice(box['open'])}")
    _add(r, "act", "R1", f"We have changed your delivery address to: {address}. It applies from the box of "
         f"{_nice(box['open'])}.",
         [{"tool": "orders_update_address", "args": {"order_id": oid, "address": address}, "key": "address"}])


def _pause_until(low, box, given):
    """(start of the pause, delivery date on which boxes come again or None)."""
    start = box["open"]
    if given.get("until_week"):
        d = _find_date(_low(str(given["until_week"])), box["today"])
        return start, _in_week(d, box["wd"]) if d else None
    # Subject and text may both say "until ...": every such clause is about the end, never about the start.
    rx = r"\b(?:until|till|til)\b([^.!?\n]*)"
    if not re.search(rx, low):
        rx = r"\bback\b([^.!?\n]*)"
    ends = [m.group(1) for m in re.finditer(rx, low)]
    start = max(start, _wanted(re.sub(rx, " ", low), box))
    for month_only in (False, True):
        for rest in ends:
            d = _find_date(rest, box["today"], month_only=month_only)
            if d:
                return start, _in_week(d, box["wd"])
    for rest in ends:
        if re.search(r"next week|week after next", rest):
            return start, _wanted(rest, box)
    m = re.search(r"\b(?:for|next)\s+(?:the\s+)?(?:next\s+)?(?:a\s+)?(\w+)\s+(?:of\s+)?(week|month)s?\b", low) \
        or re.search(r"\bfor (a) (week|month)\b", low)
    n = _number(m.group(1)) if m else None
    if n:
        return start, start + timedelta(days=7 * n * (4 if m.group(2) == "month" else 1))
    return start, None


def _do_change(r, what, text, facts, policy, now, given):
    sub = facts.get("subscription") or {}
    box = _box(sub.get("delivery_day"), facts, policy, now)
    if what == "address":
        return _do_address(r, text, facts, box, given)
    if not sub or not sub.get("id"):
        return _add(r, "handoff", "R1", reason=f"no subscription found for the {what} request")
    if str(sub.get("status") or "").lower() in ("cancelled", "canceled"):
        return _add(r, "decline", "R1", "Your subscription is already cancelled, so there is nothing to change.",
                    reason="subscription already cancelled")
    if not box:
        return _add(r, "handoff", "R1", reason="the delivery day or its cutoff is not known")
    low, sid = _low(text), sub["id"]
    if what == "swap":
        return _do_swap(r, text, sub, box, given)
    if what == "cancel":
        if re.search(r"\bcancel\w* (?:my |the |our )?(?:box|delivery|order)\b", low) \
                and not re.search(r"\bsubscription\b|\bweekly\b|\beverything\b|\baccount\b", low):
            return _add(r, "ask", "R1", "Would you like to cancel the whole subscription, or only skip the next box?")
        tail = _late_words(box, box["next"]) or " No further boxes will be sent."
        return _add(r, "act", "R1", "We have cancelled your subscription." + tail,
                    [{"tool": "subscription_cancel", "args": {"subscription_id": sid}, "key": "cancel"}])
    if what == "skip":
        wanted = _wanted(_low(str(given["week"])) if given.get("week") else low, box)
        m = re.search(r"\bnext (\w+) (?:weeks|boxes|deliveries)\b", low)
        count = (_number(m.group(1)) if m else None) or 1
        if m and not given.get("week"):
            wanted = box["next"]
        start = max(wanted, box["open"])
        dates = [start + timedelta(days=7 * i) for i in range(count)]
        return _add(r, "act", "R1", "We have skipped your box of " + ", ".join(_nice(d) for d in dates) + "."
                    + _late_words(box, wanted),
                    [{"tool": "subscription_skip", "args": {"subscription_id": sid, "week": _week(d)},
                      "key": f"skip-{_week(d)}"} for d in dates])
    start, until = _pause_until(low, box, given)
    if until is None:
        return _add(r, "ask", "R1", "Until which week would you like to pause your subscription?")
    if until <= start and until > box["open"]:
        start = box["open"]
    if until == box["open"] and not box["locked"]:
        # "Until next week" when the next box is next week's: that box is the one to pause.
        start, until = box["open"], until + timedelta(days=7)
    if until <= start:
        return _add(r, "handoff", "R1", reason="the pause would end before the first box that can still be changed")
    _add(r, "act", "R1", f"We have paused your subscription from the box of {_nice(start)}. Your boxes start again on "
         f"{_nice(until)}." + _late_words(box, box["next"]),
         [{"tool": "subscription_pause", "args": {"subscription_id": sid, "until_week": _week(until)}, "key": "pause"}])


def _do_cutoff(r, facts, policy):
    parts = []
    for day in DAYS:
        c = _cutoff(day, facts, policy)
        if c:
            parts.append(f"{day.capitalize()} boxes close {c[4]}")
    if not parts:
        return _add(r, "handoff", "R1", reason="the packing cutoffs are not known")
    _add(r, "answer", "R1", "You can change a box until its packing cutoff, in Irish time: " + "; ".join(parts)
         + ". A change after the cutoff applies to the following week.")


def _evaluate(text, photo, intents, facts, policy, now, ref, given=None):
    r, given = _result(), given or {}
    if HEALTH.search(_low(text)):
        _add(r, "handoff", None, reason="the customer reports harm to health, which no rule covers")
        return r
    for label, obj in (("order", facts.get("order")), ("subscription", facts.get("subscription"))):
        owner = (obj or {}).get("customer")
        if owner and facts.get("customer") and owner != facts["customer"]:
            _add(r, "handoff", None, reason=f"the {label} belongs to another customer")
            return r
    if not intents:
        _add(r, "handoff", None, reason="the request is not clear or no rule covers it")
        return r
    if len(intents & {"skip", "pause", "cancel"}) > 1 or {"cancel", "address"} <= intents:
        _add(r, "handoff", "R1", reason="the changes asked for contradict each other")
        return r
    if intents & MONEY:
        _do_money(r, text, photo, intents & MONEY, facts, policy, ref)
    for what in ("address", "swap", "skip", "pause", "cancel"):
        if what in intents:
            _do_change(r, what, text, facts, policy, now, given)
    if "cutoff" in intents:
        _do_cutoff(r, facts, policy)
    return r


# ---------- plans ----------

def _letter(body):
    return f"Hello,\n\n{body}\n\n{SIGN}"


def _reply(tid, body):
    return {"tool": "helpdesk_reply", "args": {"ticket_id": tid, "text": _letter(body)}, "key": "reply"}


def _status(tid, status):
    return {"tool": "helpdesk_set_status", "args": {"ticket_id": tid, "status": status}, "key": "status"}


def _team_channel(policy):
    rules = _pol(policy, "approval_rules") or []
    rules = [x for x in rules if isinstance(x, dict) and x.get("channel")] if isinstance(rules, list) else []
    money = [x for x in rules if x.get("applies_to") == "money"]
    return (money or rules or [{}])[0].get("channel")


def handoff_actions(payload, reason, policy):
    tid = _ticket_id(payload)
    if tid:
        return [_reply(tid, "Thank you for your message. A member of our team will follow up with you."),
                _status(tid, "open")]
    channel = _team_channel(policy)
    if not channel:
        return []
    p = payload or {}
    about = p.get("order_id") or p.get("subject") or p.get("approval_id") or p.get("week") or "a case"
    return [{"tool": "teamchat_post", "args": {"channel": channel, "text": f"For a person to look at: {about}. {reason}"},
             "key": "handoff"}]


def _handoff(payload, reason, policy, rules=(), before=()):
    return {"rules": list(rules), "status": "handled", "summary": f"to a person: {reason}", "handoff": True,
            "handoff_reason": reason, "actions": list(before) + handoff_actions(payload, reason, policy)}


def _finish(r, tid, payload, policy, before=(), rules=()):
    rules = list(dict.fromkeys(list(rules) + r["rules"]))
    target = dict(payload or {})
    if tid:
        target["ticket_id"] = tid
    if "handoff" in r["outs"] or (not tid and r["outs"] & {"ask", "later"}):
        return _handoff(target, r["reason"] or "more information is needed", policy, rules, before)
    actions = list(before)
    if tid and r["actions"]:
        wait = _reply(tid, "Thank you for your message. Your request is being reviewed; we will write to you as soon "
                           "as it is decided.")
        for a, key in ((wait, "waiting-reply"), (_status(tid, "pending"), "waiting-status")):
            actions.append(dict(a, when="waiting", key=key))
    actions += r["actions"]
    if tid:
        # "open" keeps a change for the following week in the team's queue until it is set.
        status = "open" if "later" in r["outs"] else "pending" if "ask" in r["outs"] else "solved"
        actions += [_reply(tid, "\n\n".join(r["say"])), _status(tid, status)]
    summary = ", ".join(sorted(r["outs"])) + ": " + (
        "; ".join(x for x in (", ".join(a["tool"] for a in r["actions"]), r["reason"]) if x) or "reply only")
    return {"rules": rules, "status": "handled", "summary": summary, "actions": actions,
            "handoff": False, "handoff_reason": ""}


def _decide_ticket(payload, facts, policy, now):
    ticket = facts.get("ticket") or {}
    tid = _ticket_id(payload) or ticket.get("id")
    if not ticket:
        return _handoff(payload, "the ticket could not be read", policy)
    if ticket.get("merged_into"):
        return {"rules": ["R5", "R11"], "status": "handled", "summary": "ticket is already merged: nothing to do",
                "actions": [], "handoff": False, "handoff_reason": ""}
    meals = _groups((facts.get("subscription") or {}).get("meals"))
    text, photo = _text_of(ticket), _has_photo(ticket)
    wants = _detect(text, meals)
    asked = _asked_at(now, facts, ticket, payload)
    first = facts.get("first")
    if not first:
        return _finish(_evaluate(text, photo, wants, facts, policy, asked, tid), tid, payload, policy)

    # The same customer wrote before about the same box: one ticket survives, and we act once.
    keep = first["id"]
    merge = [{"tool": "helpdesk_merge", "args": {"ticket_id": tid, "into_ticket_id": keep}, "key": "merge"}]
    rules = ["R5", "R11"]
    survivor = dict(payload or {}, ticket_id=keep)
    text1, photo1 = _text_of(first), _has_photo(first)
    wants1 = _detect(text1, meals)
    r1 = _evaluate(text1, photo1, wants1, facts, policy, _asked_at(now, facts, first), keep)
    r2 = _evaluate(text, photo, wants, facts, policy, asked, keep)
    if "handoff" in r1["outs"] or HEALTH.search(_low(text)):
        return _handoff(survivor, r1["reason"] or r2["reason"], policy, rules + r1["rules"], merge)
    if "ask" in r1["outs"]:
        if r1["actions"]:
            return _handoff(survivor, "the first ticket was partly handled; a person must join the two", policy,
                            rules + r1["rules"], merge)
        both = text1 + "\n" + text
        r = _evaluate(both, photo or photo1, _detect(both, meals), facts, policy, asked, keep)
        return _finish(r, keep, payload, policy, merge, rules)
    if not wants and not FOLLOW_UP.search(_low(text)):
        return _handoff(survivor, "the second message about this box is not clear", policy, rules, merge)
    new_claims = r2["claims"] - r1["claims"]
    if new_claims and r1["claims"]:
        return _handoff(survivor, "the second message names other items than the first", policy,
                        rules + r2["rules"], merge)
    known = [(a["tool"], a["args"]) for a in r1["actions"]]
    changes = [a for a in r2["actions"] if "money_cents" not in a and (a["tool"], a["args"]) not in known]
    if wants and (wants - wants1 or changes or new_claims):
        todo = {w for w in wants if w not in MONEY or new_claims or w not in wants1}
        if todo & MONEY and r1["claims"]:
            return _handoff(survivor, "the second message makes another claim about the same box", policy,
                            rules + r2["rules"], merge)
        r = _evaluate(text, photo, todo, facts, policy, asked, keep)
        r["actions"] = [a for a in r["actions"] if (a["tool"], a["args"]) not in known]
        return _finish(r, keep, payload, policy, merge, rules)
    return {"rules": rules, "status": "handled", "summary": f"merged into {keep}, no second action",
            "handoff": False, "handoff_reason": "",
            "actions": merge + [_reply(keep, "We have added your second message about this box to your first one and "
                                             "are handling both together here.")]}


def _decide_order_change(payload, facts, policy, now):
    p = dict(payload or {})
    change = p.get("change")
    if isinstance(change, dict):
        p.update({k: v for k, v in change.items() if k not in ("order_id", "ticket_id")})
    given = {"address": p.get("address") or p.get("new_address"), "week": p.get("week"),
             "until_week": p.get("until_week") or p.get("until"), "meal": p.get("meal") or p.get("new_meal")}
    if not isinstance(given["address"], str):
        given["address"] = None
    text = _text_of(p)
    said = " ".join(str(p[k]) for k in ("type", "action", "change_type", "change") if isinstance(p.get(k), str))
    wants = {w for w in ("skip", "pause", "swap", "cancel", "address") if re.search(r"(?:\b|_)" + w[:5], said.lower())}
    if not wants:
        wants = _detect(text or said, _groups((facts.get("subscription") or {}).get("meals"))) - MONEY - {"cutoff"}
    if not wants and given["address"]:
        wants = {"address"}
    ref = p.get("ticket_id") or p.get("order_id") or "order.change"
    r = _evaluate(text or said, False, wants, facts, policy, _asked_at(now, facts, p), ref, given)
    return _finish(r, _ticket_id(payload), payload, policy)


def _decide_report(payload, facts, policy, now):
    kitchen = facts.get("kitchen") or {}
    cuts = kitchen.get("cutoffs") if isinstance(kitchen.get("cutoffs"), dict) else {}
    if not cuts:
        return _handoff(payload, "the kitchen's cutoffs could not be read, packing report not filed", policy, ["R9"])
    week = (payload or {}).get("week")
    if not week:
        dt = _parse_dt(now)
        wds = [DAYS.index(str(d).lower()) for d in cuts if str(d).lower() in DAYS]
        if dt is None or not wds:
            return _handoff(payload, "the week of the packing report is not known", policy, ["R9"])
        today = _local(dt, kitchen.get("tz") or "Europe/Dublin").date()
        week = _week(today + timedelta(days=min((w - today.weekday()) % 7 for w in wds)))
    lines = [f"Packing report for week {week}.", f"Cutoffs ({kitchen.get('tz') or 'Europe/Dublin'}): " + "; ".join(
        f"{d} boxes close {c.get('day')} {c.get('time')}" for d, c in cuts.items() if isinstance(c, dict)) + "."]
    boxes = facts.get("boxes")
    if boxes:
        pack, left_out = {}, 0
        for b in boxes:
            skipped = b.get("skipped_weeks") or b.get("skips") or []
            off = (str(b.get("status") or "").lower() in ("paused", "skipped", "cancelled", "canceled")
                   or b.get("skipped") is True or b.get("paused") is True
                   or (isinstance(skipped, list) and week in skipped))
            if off:
                left_out += 1
                continue
            names = ", ".join(str(m.get("name")) if isinstance(m, dict) else str(m)
                              for m in (b.get("meals") or b.get("items") or []))
            pack.setdefault(str(b.get("delivery_day") or "Day not known"), []).append(
                str(b.get("id") or b.get("subscription_id") or "box") + (f" ({names})" if names else ""))
        for day, ids in pack.items():
            lines.append(f"{day}: {len(ids)} to pack: " + "; ".join(ids) + ".")
        lines.append(f"Boxes to pack: {sum(len(v) for v in pack.values())}. "
                     f"Left out (skipped, paused or cancelled): {left_out}.")
    else:
        lines.append("Skipped and paused boxes are not to be packed. No list of boxes came with the schedule, "
                     "so none are counted here.")
    return {"rules": ["R9"], "status": "handled", "summary": f"packing report filed for {week}", "handoff": False,
            "handoff_reason": "", "actions": [{"tool": "kitchen_file_packing_report",
                                               "args": {"week": week, "summary": "\n".join(lines)}, "key": "report"}]}


def decide(kind, payload, facts, policy, now):
    payload, facts = payload or {}, facts or {}
    if kind == "ticket.created":
        return _decide_ticket(payload, facts, policy, now)
    if kind == "order.change":
        return _decide_order_change(payload, facts, policy, now)
    if kind == "schedule.packing_report":
        return _decide_report(payload, facts, policy, now)
    if kind in ("approval.decided", "refund.settled"):
        said = facts.get("approval") or {}
        state = str(payload.get("status") or payload.get("decision") or said.get("status") or "").lower()
        if kind == "approval.decided" and state in ("rejected", "denied", "declined"):
            return _handoff(payload, "the approval was rejected, nothing was done", policy, ["R8"])
        if kind == "refund.settled" and state in ("failed", "rejected", "denied", "error"):
            return _handoff(payload, "the refund did not settle", policy, ["R8"])
        what = "approval decision noted; the held actions follow it" if kind == "approval.decided" \
            else "refund completion confirmed"
        return {"rules": ["R8"], "status": "handled", "summary": what, "actions": [], "handoff": False,
                "handoff_reason": ""}
    return {"rules": [], "status": "handled", "summary": f"{kind}: nothing to do", "actions": [], "handoff": False,
            "handoff_reason": ""}


# ---------- reading ----------

async def _read_first(ticket, tid, facts, read, policy):
    """The earliest other ticket of this customer about the same box, or None."""
    cust, oid = ticket.get("customer"), ticket.get("order_id") or facts.get("order_id")
    sid = ticket.get("subscription_id")
    if not cust:
        return None
    ids = []
    for query in (oid, cust):
        if query:
            for x in _ids(await read("helpdesk_search", {"query": query}), "ticket_ids", "tickets", "items"):
                if x != str(tid) and x not in ids:
                    ids.append(x)
    mine = _parse_dt(ticket.get("created_at"))
    day = (facts.get("subscription") or {}).get("delivery_day")
    best = None
    for x in ids:
        other = _unwrap(await read("helpdesk_get_ticket", {"ticket_id": x}), "ticket")
        if not other or other.get("merged_into") or other.get("customer") != cust:
            continue
        theirs = _parse_dt(other.get("created_at"))
        if oid and other.get("order_id"):
            same = other["order_id"] == oid
        else:
            a, b = _box(day, facts, policy, mine), _box(day, facts, policy, theirs)
            same = bool(sid and other.get("subscription_id") == sid and a and b and a["next"] == b["next"])
        if not same:
            continue
        if mine and theirs and mine != theirs:
            earlier = theirs < mine
        else:
            earlier = (len(x), x) < (len(str(tid)), str(tid))
        if not earlier:
            continue
        rank = (theirs or datetime.max.replace(tzinfo=timezone.utc), len(x), x)
        if best is None or rank < best[0]:
            best = (rank, dict(other, id=other.get("id") or x))
    return best[1] if best else None


async def _read_order(oid, sid, facts, read, with_payments):
    if oid:
        facts["order_id"] = oid
        facts["order"] = _unwrap(await read("orders_get", {"order_id": oid}), "order")
        if with_payments:
            facts["payments"] = _unwrap(await read("payments_get", {"order_id": oid}), "payment", "payments")
        sid = sid or facts["order"].get("subscription_id")
    if sid:
        sub = _unwrap(await read("orders_get_subscription", {"subscription_id": sid}), "subscription")
        facts["subscription"] = dict(sub, id=sub.get("id") or sid) if sub else {}


async def _read_boxes(payload, read):
    """Boxes named by the schedule itself: no tool lists all subscriptions."""
    boxes, sids = [], []
    for key, val in payload.items():
        if not isinstance(val, list):
            continue
        for x in val:
            if isinstance(x, dict):
                if x.get("status") or x.get("delivery_day"):
                    boxes.append(x)
                elif x.get("subscription_id"):
                    sids.append(x["subscription_id"])
            elif isinstance(x, str) and "subscription" in key:
                sids.append(x)
            elif isinstance(x, str) and ("order" in key or "customer" in key):
                oids = [x] if "order" in key else _ids(await read("orders_search", {"customer": x}), "order_ids", "orders")
                for oid in oids:
                    order = _unwrap(await read("orders_get", {"order_id": oid}), "order")
                    if order.get("subscription_id"):
                        sids.append(order["subscription_id"])
    for sid in dict.fromkeys(sids):
        sub = _unwrap(await read("orders_get_subscription", {"subscription_id": sid}), "subscription")
        if sub:
            boxes.append(dict(sub, id=sub.get("id") or sid))
    return boxes


async def gather(kind, payload, read, policy):
    payload, facts = payload or {}, {}
    if kind == "ticket.created":
        tid = _ticket_id(payload)
        if not tid:
            return facts
        ticket = _unwrap(await read("helpdesk_get_ticket", {"ticket_id": tid}), "ticket")
        facts["ticket"] = ticket
        if not ticket or ticket.get("merged_into"):
            return facts
        facts["customer"] = ticket.get("customer")
        oid = ticket.get("order_id")
        if not oid and facts["customer"]:
            ids = _ids(await read("orders_search", {"customer": facts["customer"]}), "order_ids", "orders", "items")
            facts["order_choices"] = ids
            low = _text_of(ticket).lower()
            named = [i for i in ids if re.search(r"(?<!\w)" + re.escape(i.lower()) + r"(?!\w)", low)]
            oid = named[0] if len(named) == 1 else (ids[0] if len(ids) == 1 else None)
        await _read_order(oid, ticket.get("subscription_id"), facts, read, True)
        facts["kitchen"] = _unwrap(await read("kitchen_get_cutoffs", {}))
        facts["first"] = await _read_first(ticket, tid, facts, read, policy)
    elif kind == "order.change":
        change = payload.get("change") if isinstance(payload.get("change"), dict) else {}
        oid = payload.get("order_id") or change.get("order_id")
        sid = payload.get("subscription_id") or change.get("subscription_id")
        await _read_order(oid, sid, facts, read, False)
        facts["customer"] = ((facts.get("order") or {}).get("customer")
                             or (facts.get("subscription") or {}).get("customer"))
        facts["kitchen"] = _unwrap(await read("kitchen_get_cutoffs", {}))
    elif kind == "schedule.packing_report":
        facts["kitchen"] = _unwrap(await read("kitchen_get_cutoffs", {}))
        facts["boxes"] = await _read_boxes(payload, read)
    elif kind == "approval.decided" and payload.get("approval_id"):
        facts["approval"] = _unwrap(await read("teamchat_get_approval", {"approval_id": payload["approval_id"]}),
                                    "approval")
    return facts