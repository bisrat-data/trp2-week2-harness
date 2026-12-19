"""Larkspur Pantry box desk: what to read (gather) and what to decide (decide).

OPEN POINT FOR THE FRAME'S OWNER (not fixable in this file): two refunds are still held although no rule asks for it:
a missing item of exactly missing_item_approval_limit_cents, and a spoiled item one cent below approval_limit_cents.
For both, this file returns a plain payments_refund without "needs_approval". Both holds would be explained if the
frame compared EVERY refund with the rule whose applies_to is "missing_item_refund" and ignored that rule's at_limit
"no_approval_needed". Please check that there. Refunds are not split, relabelled or left without money_cents here to
get past a hold: that would defeat the approval check.

Cutoffs: a ticket is judged by the moment the customer wrote it (the ticket's created_at), and by the frame's clock
only when that is missing. If a delivery is retried long after it was written, the kitchen may already have packed.
"""
import re
import unicodedata
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

SIGN = "\n\nLarkspur Pantry Customer Care"
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
MONTH_RE = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
            r"sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
           "nine": 9, "ten": 10, "both": 2, "couple": 2}
NUM_RE = r"(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|both|couple)"
STOP = {"and", "the", "with", "of", "in", "a"}
FILL = set("""the a an my our your his her this that these those one two three four five six both all only of and or
but for with to into from in on at is was were are be been has have had not never no did didn didn't wasn't weren't
isn't hasn't haven't don't please missing spoiled spoilt mouldy moldy rotten off bad gone went came arrived smelled
smelt smells i we it they them you instead meal meals dish portion portions box again today yesterday because as so
swap switch exchange change replace also just when which get got receive received find left out would could can
thanks thank x some""".split())

MISSING = re.compile(
    r"\bmissing\b|\bnot in (?:the|my|our) (?:box|order|delivery)|\b(?:wasn't|weren't|isn't|was not|were not) "
    r"(?:in|there|included|delivered|packed)\b|\b(?:didn't|did not|never|haven't|have not|hasn't|has not) "
    r"(?:\w+ )?(?:arrived?|come|came|got|get|receive|received|turn|turned|show|showed|delivered)\b"
    r"|\bleft out\b|\bforgot(?:ten)?\b|\bnot (?:included|delivered|received)\b")
WHOLE_BOX = re.compile(
    r"\b(?:box|order|delivery|parcel|package|everything)(?: has| have| was| is)? (?:never|not|didn't|did not|hasn't"
    r"|has not|wasn't)\b.{0,14}(?:arriv|com|came|deliver|turn|receiv|show)"
    r"|\b(?:whole|entire) (?:box|order|delivery) (?:was |is |went )?missing|\beverything (?:was |is )?missing"
    r"|\bnothing (?:has )?(?:arrived|came|come|was delivered)"
    r"|\b(?:never|didn't|did not|haven't|have not) (?:got|get|receive|received) (?:my|the|our|any) (?:box|order|delivery)\b")
SPOILED = re.compile(
    r"\bspoil|\bmou?ld|\brott|\brancid|\b(?:gone|went|going|was|were|is|are|smell\w*|smelt|came|arrived|tast\w+|turned)"
    r"(?: \w+)? (?:off|bad|sour)\b|\bstale\b|\bexpired\b|\bpast its\b|\binedible\b|\bslimy\b|\bstink|\bstank\b")
GOOD = re.compile(r"\b(?:great|fine|good|lovely|delicious|ok|okay|perfect|arrived|came|there|got|received|only|"
                  r"enjoyed|loved|liked|ordered|paid)\b")


# ---------- small helpers ----------

def pol(policy, key, default=None):
    v = (policy or {}).get(key, default)
    if isinstance(v, dict) and "value" in v:
        v = v["value"]
    return v


def rec(answer, *wrappers):
    """The record inside a read answer, wrapped or not; {} when there is none."""
    if isinstance(answer, list):
        answer = next((x for x in answer if isinstance(x, dict)), {})
    if not isinstance(answer, dict):
        return {}
    for w in wrappers:
        if isinstance(answer.get(w), dict):
            inner = dict(answer[w])
            if answer.get("_text") and not inner.get("_text"):
                inner["_text"] = answer["_text"]
            return inner
    return answer


def ids(answer, *keys):
    if isinstance(answer, dict):
        for k in keys + ("items", "ids", "results"):
            if isinstance(answer.get(k), list):
                answer = answer[k]
                break
        else:
            return []
    out = []
    for x in answer if isinstance(answer, list) else []:
        if isinstance(x, dict):
            x = x.get("id") or x.get("ticket_id") or x.get("order_id")
        if x and str(x) not in out:
            out.append(str(x))
    return out


def cents(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def norm(text):
    text = str(text or "").replace("\u2019", "'").replace("\u2018", "'")
    text = unicodedata.normalize("NFKD", text)
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def stem(word):
    w = word[:-2] if word.endswith("'s") else word.strip("'")
    if len(w) > 4 and w.endswith("ies"):
        w = w[:-3] + "y"
    elif len(w) > 4 and re.search(r"(?:sh|ch|ss|x|z|o)es$", w):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    if len(w) > 4 and w.endswith("ie"):
        w = w[:-2] + "y"
    return "veg" if w in ("vegetable", "veggy") else w


def words(text):
    return re.findall(r"[a-z0-9']+", norm(text))


def number(tok):
    if tok in NUMBERS:
        return NUMBERS[tok]
    m = re.fullmatch(r"(\d{1,2})x?", tok)
    return int(m.group(1)) if m and 0 < int(m.group(1)) <= 50 else None


def ticket_text(ticket):
    return str(ticket.get("_text") or ticket.get("text") or "")


def ticket_id_of(payload):
    payload = payload if isinstance(payload, dict) else {}
    t = payload.get("ticket")
    return payload.get("ticket_id") or (t.get("id") if isinstance(t, dict) else None)


# ---------- finding meals in loose customer words ----------

def mark(text, names):
    """Replace every meal mentioned by \\x01<n>\\x02. Returns (text, [(name, qty)]).
    qty None = not said, 0 = plural without a number."""
    text = norm(text)
    toks = [(m.start(), m.end(), m.group()) for m in re.finditer(r"[a-z0-9']+", text)]
    stems = [stem(t[2]) for t in toks]
    sets = {n: {stem(w) for w in words(n)} - STOP for n in names}
    used = [False] * len(toks)
    spans, full = [], set()
    for n in sorted(sets, key=lambda k: -len(sets[k])):
        want, i = sets[n], 0
        while want and i < len(toks):
            if not used[i] and stems[i] in want:
                seen, j = set(), i
                while j < len(toks) and not used[j] and seen != want and (stems[j] in want or stems[j] in STOP):
                    if stems[j] in want:
                        seen.add(stems[j])
                    j += 1
                if seen == want:
                    used[i:j] = [True] * (j - i)
                    spans.append((i, j, n))
                    full.add(n)
                    i = j
                    continue
            i += 1
    for i in range(len(toks)):
        if used[i] or stems[i] in STOP:
            continue
        owners = [n for n in sets if stems[i] in sets[n]]
        if len(owners) != 1 or owners[0] in full:
            continue
        j = i + 1
        while j < len(toks) and not used[j] and stems[j] in sets[owners[0]]:
            j += 1
        before = (i == 0 or used[i - 1] or toks[i - 1][2] in FILL or number(toks[i - 1][2])
                  or text[toks[i - 1][1]:toks[i][0]].strip())
        after = (j >= len(toks) or used[j] or toks[j][2] in FILL or re.fullmatch(r"x?\d+", toks[j][2])
                 or text[toks[j - 1][1]:toks[j][0]].strip())
        if before and after:
            used[i:j] = [True] * (j - i)
            spans.append((i, j, owners[0]))
    spans.sort()
    out, pos, found = [], 0, []
    for i, j, n in spans:
        qty, k = None, i - 1
        while k >= 0 and i - k <= 6 and not used[k]:
            w = toks[k][2]
            if number(w):
                qty = number(w)
            elif w == "all":
                qty = 0
            elif w not in ("of", "the", "my", "our", "x", "those", "these", "portion", "portions"):
                break
            k -= 1
        if qty is None and j < len(toks):
            m = re.fullmatch(r"x(\d{1,2})", toks[j][2])
            if m:
                qty = int(m.group(1)) or None
            elif toks[j][2] == "x" and j + 1 < len(toks):
                qty = number(toks[j + 1][2])
        if qty is None:
            own = set(words(n))
            if any(t[2].endswith("s") and not t[2].endswith("'s") and t[2] not in own and stem(t[2]) != t[2]
                   for t in toks[i:j]):
                qty = 0
        out.append(text[pos:toks[i][0]])
        out.append(f"\x01{len(found)}\x02")
        pos = toks[j - 1][1]
        found.append((n, qty))
    out.append(text[pos:])
    return "".join(out), found


def order_groups(order):
    groups = {}
    items = order.get("items")
    if isinstance(items, dict):
        items = list(items.values())
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict) or not it.get("name"):
            continue
        qty = next((it[k] for k in ("quantity", "qty", "count") if cents(it.get(k))), 1)
        price = cents(it.get("price"))
        g = groups.setdefault(str(it["name"]), {"price": price, "count": 0})
        g["count"] += qty
        if g["price"] != price:
            g["price"] = None
    return groups


def find_claims(text, groups):
    """{"missing": {meal: qty}, "spoiled": {meal: qty}}; a kind with {} was claimed without a clear meal."""
    marked, found = mark(text, list(groups))
    out = {}
    if MISSING.search(marked) or WHOLE_BOX.search(marked):
        out["missing"] = {}
    if SPOILED.search(marked):
        out["spoiled"] = {}
    if not out:
        return out

    def add(kind, idx):
        name, qty = found[idx]
        old = out.setdefault(kind, {}).get(name)
        if old is None or qty == 0 or (old != 0 and (qty or 0) > old):
            out[kind][name] = 1 if qty is None else qty

    for seg in re.split(r"[.!?;\n]|\bbut\b|\bhowever\b|\balthough\b|\bthough\b|\bwhile\b", marked):
        pending, last = [], None
        for chunk in re.split(r",|\band\b|&|\+", seg):
            here = [int(x) for x in re.findall(r"\x01(\d+)\x02", chunk)]
            kind = "spoiled" if SPOILED.search(chunk) else "missing" if MISSING.search(chunk) else None
            if kind:
                for i in pending + here:
                    add(kind, i)
                pending, last = [], kind
            elif GOOD.search(chunk):
                pending = []
            else:
                pending += here
        if last:
            for i in pending:
                add(last, i)
    if any(out.values()):
        return {k: v for k, v in out.items() if v}
    kind = "spoiled" if "spoiled" in out else "missing"
    if kind == "missing" and WHOLE_BOX.search(marked):
        return {"missing": {}}
    mentioned = {n for n, _ in found}
    name = next(iter(mentioned)) if len(mentioned) == 1 else None
    if name is None and len(groups) == 1:
        name = next(iter(groups))
    if name is None:
        return {kind: {}}
    m = re.search(r"\b" + NUM_RE + r"\s+(?:(?:of (?:them|those|the \w+)|meals?|items?|portions?)\s+)?"
                  r"(?:was|were|is|are|has|have|never|didn't|did)\b", marked)
    if m:
        return {kind: {name: number(m.group(1)) or 1}}
    if re.search(r"\bonly\b", marked) and any((q or 0) > 1 for _, q in found):
        return {kind: {}}
    quantities = [q for n, q in found if n == name and q is not None]
    qty = 0 if 0 in quantities else max(quantities, default=1)
    return {kind: {name: qty}}


# ---------- dates and cutoffs ----------

def zone(name):
    try:
        return ZoneInfo(str(name))
    except Exception:
        return None


def to_dt(value, tz):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, timezone.utc).astimezone(tz)
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    return value.replace(tzinfo=tz) if value.tzinfo is None else value.astimezone(tz)


def day_index(name):
    n = norm(name).strip()[:3]
    return next((i for i, d in enumerate(DAYS) if len(n) == 3 and d.startswith(n)), None)


def iso_week(d):
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def nice(d):
    return f"{DAYS[d.weekday()].capitalize()} {d.day} {d.strftime('%B')}"


def schedule(facts, policy, now, asked=None, own_box=False):
    """The next box still open for changes, judged by the packing cutoff of its delivery day.
    asked: when the customer asked (else the clock). own_box: judge the order's own box if it is still to come."""
    sub, order = facts.get("subscription") or {}, facts.get("order") or {}
    kitchen = facts.get("cutoffs") or {}
    idx = day_index(sub.get("delivery_day"))
    if idx is None:
        try:
            idx = datetime.fromisoformat(str(order.get("delivered_at")).replace("Z", "+00:00")).weekday()
        except ValueError:
            return None
    day = DAYS[idx]
    tz_name = kitchen.get("tz")
    m = re.match(r"\s*([A-Za-z]+)\s+(\d{1,2}):(\d{2})(?:\s+(\S+))?", str(pol(policy, f"cutoff_{day}_box") or ""))
    if m:
        cut_day, hh, mm = day_index(m.group(1)), int(m.group(2)), int(m.group(3))
        tz_name = m.group(4) or tz_name
    else:
        table = kitchen.get("cutoffs") if isinstance(kitchen.get("cutoffs"), dict) else {}
        row = next((v for k, v in table.items() if day_index(k) == idx and isinstance(v, dict)), {})
        t = re.match(r"(\d{1,2}):(\d{2})", str(row.get("time") or ""))
        if not t:
            return None
        cut_day, hh, mm = day_index(row.get("day")), int(t.group(1)), int(t.group(2))
    tz = zone(tz_name)
    if tz is None or cut_day is None:
        return None
    local = (to_dt(asked, tz) or to_dt(now, tz)
             or to_dt((facts.get("ticket") or {}).get("created_at"), tz))
    if local is None:
        return None
    nxt = local.date() + timedelta(days=(idx - local.weekday()) % 7)
    if own_box:
        due = to_dt(order.get("delivered_at"), tz)
        if due and due.date() >= nxt and due.weekday() == idx:
            nxt = due.date()
    cutoff = datetime.combine(nxt - timedelta(days=((idx - cut_day) % 7) or 7), time(hh, mm), tzinfo=tz)
    late = local >= cutoff
    return {"day": idx, "today": local.date(), "late": late, "closed": nxt if late else None,
            "open": nxt + timedelta(days=7) if late else nxt,
            "cutoff": f"{DAYS[cut_day].capitalize()} {hh:02d}:{mm:02d} Irish time"}


def said_date(text, today):
    """A calendar date or week the customer named, or None."""
    t = norm(text)
    try:
        m = re.search(r"\b(\d{4})-?w(\d{1,2})\b", t)
        if m:
            return date.fromisocalendar(int(m.group(1)), int(m.group(2)), 1)
        m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        m = re.search(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{4})\b", t)
        if m:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        m = re.search(r"\bweek (\d{1,2})\b", t)
        if m:
            d = date.fromisocalendar(today.isocalendar()[0], int(m.group(1)), 1)
            if d + timedelta(days=6) < today:
                d = date.fromisocalendar(today.isocalendar()[0] + 1, int(m.group(1)), 1)
            return d
        m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?(?: of)? " + MONTH_RE + r"\b", t)
        dd, mon = (m.group(1), m.group(2)) if m else (None, None)
        if not m:
            m = re.search(r"\b" + MONTH_RE + r" (\d{1,2})(?:st|nd|rd|th)?\b", t)
            if m:
                mon, dd = m.group(1), m.group(2)
        if m:
            month = MONTHS.index(mon[:3]) + 1
            d = date(today.year, month, int(dd))
            return d if d >= today else date(today.year + 1, month, int(dd))
        m = re.search(r"\b(?:until|till|til) (?:the )?(start of |beginning of |end of )?" + MONTH_RE + r"\b", t)
        if m:
            month = MONTHS.index(m.group(2)[:3]) + 1
            year = today.year + (1 if month < today.month else 0)
            if (m.group(1) or "").startswith("end"):
                year, month = (year + 1, 1) if month == 12 else (year, month + 1)
            return date(year, month, 1)
    except ValueError:
        return None
    return None


def week_count(text):
    t = norm(text)
    m = re.search(r"\b(?:for|next|following|skip|pause)(?: the| a| my)?(?: next| following)? " + NUM_RE +
                  r"(?: of)? (?:weeks?|boxes|deliveries)\b", t)
    if m:
        return number(m.group(1))
    if re.search(r"\bfor (?:a|one|the next) month\b", t):
        return 4
    if re.search(r"\bfor (?:a|the) week\b", t):
        return 1
    return None


def pause_end(text, today):
    """(date, explicit): when the pause should end; explicit when it was said with until/till/back/resume."""
    t = norm(text)
    m = re.search(r"\b(?:until|till|til|through|back|resum\w*|restart\w*)\b", t)
    if m:
        rest = t[m.start():]
        d = said_date(rest, today)
        if d is None:
            if re.search(r"\bnew year", rest):
                d = date(today.year + 1, 1, 1)
            elif re.search(r"\b(?:christmas|xmas)\b", rest):
                d = date(today.year, 12, 26)
            elif re.search(r"\bnext month\b", rest):
                d = date(today.year + today.month // 12, today.month % 12 + 1, 1)
            if d:  # the first full week from that day on
                d += timedelta(days=-d.weekday() % 7)
        if d:
            return d, True
    return said_date(t, today), False


# ---------- what the customer asks for ----------

def extract_address(text):
    t = str(text or "").replace("\u2019", "'")
    pats = (r"new (?:delivery )?address(?: is| will be)?\s*[:\-]?\s*(?:to\s+)?(.+)",
            r"address\b[^.\n]{0,60}?\bto\b\s*[:\-]?\s*(.+)",
            r"address\s*(?:is(?: now)?|:)\s*(.+)",
            r"(?:moved|moving|move) to\s+(.+)",
            r"(?:deliver|send|ship)\w*\b[^.\n]{0,60}?\bto\b\s*[:\-]?\s*(.+)")
    for p in pats:
        for m in re.finditer(p, t, re.I):
            a = re.split(r"\n|[!?;]|(?<!\bSt)(?<!\bRd)(?<!\bAve)(?<!\bApt)(?<!\bNo)(?<!\bCo)\.(?:\s|$)",
                         m.group(1))[0]
            a = re.split(r",?\s+(?:from|starting|instead|please|thanks|thank|as of|before|until|for|because|and "
                         r"(?:please|also|i|my|the))\b", a, flags=re.I)[0].strip(" ,.:-\"'")
            if 5 < len(a) <= 200 and (re.search(r"\d", a) or "," in a):
                return a
    return None


def find_intents(text, names, claims):
    t, found = mark(text, names)
    t = re.sub(r"\b(?:don't|do not|not|never|without|rather than|instead of|no need to)(?: \w+){0,3}? "
               r"(cancel\w*|skip\w*|paus\w*|swap\w*)", " ", t)
    t = re.sub(r"\b(?:or|otherwise)(?: else)? (?:i|we)(?:'ll| will| am going to| may| might)(?: \w+)? cancel\w*", " ", t)
    t = re.sub(r"\b(?:thinking (?:of|about)|considering) cancel\w*", " ", t)
    out = [k for k in ("missing", "spoiled") if k in claims]
    address = re.search(r"\b(?:chang|updat|new|different|correct|switch)\w*\b.{0,40}\baddress\b"
                        r"|\baddress\b.{0,30}\b(?:change|to|is)\b|\bmov(?:ed|ing) (?:house|home|to)\b"
                        r"|\bdeliver (?:it|them|my|the|this)\b.{0,40}\bto \d", t)
    if address and not re.search(r"\baddress (?:this|the|my) (?:issue|problem|matter)", t):
        out.append("address")
    if re.search(r"\b(?:swap|switch|exchang)", t) or (
            not claims and found and re.search(r"\b(?:replac|chang|instead)", t)):
        day_change = re.search(r"\b(?:day|slot)\b", t) and not found
        if not day_change and not ("address" in out and not found) and not (
                claims and not re.search(r"\bswap", t)):
            out.append("swap")
    pause = re.search(r"\bpaus|\bon hold\b|\bsuspend", t)
    week_cancel = re.search(r"\bcancel\w*\b.{0,30}\b(?:this|next|coming) (?:week|box|delivery|order|"
                            r"tuesday|thursday|saturday)|\bcancel (?:my|the) next\b", t)
    skip = week_cancel or re.search(r"\bskip|\b(?:don't|do not) (?:send|deliver|want)\b.{0,30}\b(?:this|next) week", t)
    whole = re.search(r"\bunsubscribe|\b(?:cancel\w*|end|stop|terminate|close)\b.{0,30}\b(?:subscription|membership|"
                      r"account|plan)\b", t)
    if whole:
        out.append("cancel")
    elif pause:
        out.append("pause")
    elif skip:
        out.append("skip")
    elif re.search(r"\bcancel", t):
        one = re.search(r"\bcancel\w*\b.{0,20}\b(?:box|order|delivery)\b", t)
        out.append("cancel_unclear" if one else "cancel")
    return out


def has_photo(ticket):
    atts = ticket.get("attachments")
    if isinstance(atts, (str, dict)):
        atts = [atts]
    for a in atts if isinstance(atts, list) else []:
        blob = str(a).lower()
        if not a:
            continue
        if re.search(r"image|photo|\.(?:jpe?g|png|heic|heif|webp|gif)", blob):
            return True
        if not re.search(r"\.(?:pdf|docx?|txt|csv|xlsx?|zip|eml|html?|mp3|wav)\b|application/|text/|audio/", blob):
            return True
    return False


def meals_of(sub):
    meals = sub.get("meals")
    return [m for m in meals if isinstance(m, dict) and m.get("name")] if isinstance(meals, list) else []


def swap_target(text, names):
    """(target meal or None, source meal or None, state) state: named | open | unknown"""
    t, found = mark(text, names)
    det = r"(?:(?:the|a|an|some|your|my|one|two|another) )*"
    source = None
    m = re.search(r"\b(?:instead of|swap|switch|replace|exchange|change|from) " + det + r"\x01(\d+)\x02", t)
    if m:
        source = int(m.group(1))
    hits = [int(x) for x in re.findall(r"\b(?:for|to|with|into) " + det + r"\x01(\d+)\x02", t)]
    hits += [int(x) for x in re.findall(r"\x01(\d+)\x02 instead\b(?! of)", t)]
    hits = [h for h in hits if h != source]
    src = found[source][0] if source is not None else None
    if hits:
        return found[hits[-1]][0], src, "named"
    others = {n for n, _ in found} - {src}
    if src and len(others) == 1 and re.search(r"\binstead of\b", t):
        return others.pop(), src, "named"
    if src is None and found:
        src = found[0][0]
    m = re.search(r"\x02 (?:\w+ ){0,3}?(?:for|with|to|into) (?:the |a |an |some )?(\w+)", t)
    if m and m.group(1) not in ("something", "anything", "another", "different", "other", "else", "next", "this",
                                "my", "me", "any", "whatever", "one", "please"):
        return None, src, "unknown"
    return None, src, "open"


def allergen_list(value):
    if isinstance(value, str):
        value = re.split(r"[,;/]", value)
    return [" ".join(stem(w) for w in words(a)) for a in value if str(a).strip()] if isinstance(value, list) else None


ALIKE = [{"milk", "dairy", "lactose"}, {"gluten", "wheat"}, {"soy", "soya", "soybean"}, {"egg"},
         {"shellfish", "crustacean", "prawn", "shrimp"}, {"peanut", "groundnut"}]


def clash(declared, contained):
    for d in declared:
        for c in contained:
            dw, cw = set(d.split()), set(c.split())
            if d == c or (dw & cw) - {"free", "tree"}:
                return c
            if any(dw & g and cw & g for g in ALIKE):
                return c
            if (d == "nut" and "nut" in c) or (c == "nut" and "nut" in d):
                return c
    return None


# ---------- one part of the answer per request ----------

def part(outcome, say, rules, actions=None, **more):
    return dict({"outcome": outcome, "say": say, "rules": rules, "actions": actions or []}, **more)


def money(amount, currency):
    return f"{amount / 100:.2f} {currency}"


def refund_part(kind, wanted, ctx):
    policy, order = ctx["policy"], ctx["order"]
    rule = "R2" if kind == "missing" else "R3"
    if not order.get("id"):
        if ctx["choices"]:
            return part("ask", "Could you tell us which order this is about? Your orders are: "
                        + ", ".join(ctx["choices"]) + ".", [rule])
        return part("handoff", "", [rule], reason=f"{rule}: {kind} item, but no order was found")
    if kind == "spoiled" and pol(policy, "spoiled_item_requires_photo", True) and not ctx["photo"]:
        return part("ask", "We are sorry that a meal was not in good condition. Could you reply with a photo of it"
                    + ("" if wanted else " and the name of the meal") +
                    "? We need a photo before we can refund a spoiled item.", ["R3"])
    if kind == "missing" and not wanted and WHOLE_BOX.search(norm(ctx["text"])):
        return part("handoff", "", ["R2"], reason="The whole box is reported as not delivered; no rule covers this")
    if not ctx["groups"]:
        return part("handoff", "", [rule], reason=f"{rule}: the order lists no items or prices")
    if not wanted:
        return part("ask", f"Could you tell us which meal was {kind}, and how many? Your order has: "
                    + ", ".join(ctx["groups"]) + ".", [rule])
    if pol(policy, f"{kind}_item_remedy", "card_refund") != "card_refund":
        return part("handoff", "", [rule], reason=f"{rule}: the remedy in the policy is not a card refund")
    amount, names = 0, []
    for name, qty in sorted(wanted.items()):
        g = ctx["groups"][name]
        qty = qty or g["count"]
        if g["price"] is None or g["price"] <= 0:
            return part("handoff", "", [rule], reason=f"{rule}: no clear price for {name}")
        g["claimed"] = g.get("claimed", 0) + qty
        if g["claimed"] > g["count"]:
            return part("handoff", "", [rule], reason=f"{rule}: more {name} reported than the order contains")
        amount += g["price"] * qty
        names.append(f"{qty} x {name}")
    if ctx["left"] is None:
        return part("handoff", "", [rule], reason=f"{rule}: the remaining amount of the order is unknown")
    if ctx["left"] <= 0:
        return part("decline", "This order has already been refunded in full, so we cannot refund it again.", [rule])
    if amount > ctx["left"]:
        # The rule says the meal's price, the order cannot cover it: a person decides, no money moves.
        return part("handoff", "", [rule],
                    reason=f"{rule}: the refund of {money(amount, ctx['currency'])} is above the remaining "
                           f"{money(ctx['left'], ctx['currency'])} of the order")
    ctx["left"] -= amount
    listed = ", ".join(names)
    say = (f"We are sorry about the {kind} item ({listed}). We have started a refund of "
           f"{money(amount, ctx['currency'])} to the card you paid with.")
    rules, approval = [rule], None
    if kind == "missing":
        # The frame cannot see that a refund is for a missing item, so this condition is named here.
        for r in pol(policy, "approval_rules") or []:
            if isinstance(r, dict) and r.get("applies_to") == "missing_item_refund":
                limit = cents(r.get("limit"))
                if limit is None:
                    limit = cents(pol(policy, r.get("limit")))
                if limit is None or amount > limit or (amount == limit and r.get("at_limit") == "needs_approval"):
                    approval = r.get("id")
                    rules.append("R12")
    act = {"tool": "payments_refund",
           "args": {"order_id": order["id"], "amount": amount,
                    "reason": f"{rule} {kind} item: {listed}" + (f" (ticket {ctx['tid']})" if ctx["tid"] else "")},
           "money_cents": amount, "key": f"refund-{kind}",
           "applies_to": f"{kind}_item_refund"}  # what this refund is for, in the words of the approval rules
    return part("do", say, rules, [act], approval=approval, wait=f"your refund for the {kind} item ({listed})")


def late_note(s):
    return (f"The packing cutoff for the box of {nice(s['closed'])} ({s['cutoff']}) has passed, so that box "
            "stays as it is. ") if s["late"] else ""


def swap_part(ctx, s):
    sub, given = ctx["sub"], ctx["given"]
    meals = meals_of(sub)
    by_name = {str(m["name"]): m for m in meals}
    declared = allergen_list(sub.get("allergens"))
    if declared is None or not meals:
        return part("handoff", "", ["R4"], reason="R4: allergens or meals of the subscription are unknown")
    if given.get("meal"):
        hits = mark(str(given["meal"]), list(by_name))[1]
        target, source, state = (hits[0][0], None, "named") if hits else (None, None, "unknown")
    else:
        target, source, state = swap_target(ctx["text"], list(dict.fromkeys(list(by_name) + list(ctx["groups"]))))
    if target and target not in by_name:
        target, state = None, "unknown"

    def status(name):
        contained = allergen_list(by_name[name].get("allergens"))
        if contained is None:
            return None if declared else ""
        return clash(declared, contained) or ""

    others = [n for n in by_name if n != source]
    safe = [n for n in others if status(n) == ""]
    if target is None:
        if state == "open" and source:
            if not others or (not safe and any(status(n) is None for n in others)):
                return part("handoff", "", ["R4"], reason="R4: no meal with known allergens to swap into")
            if not safe:
                return part("decline", "We cannot make this swap: every other meal available contains an allergen "
                            "declared on your subscription. Your box stays as it is.", ["R4"])
            if len(safe) == 1:
                target = safe[0]
        if target is None:
            if not safe:
                return part("handoff", "", ["R4"], reason="R4: the requested meal is not known and no safe swap exists")
            return part("ask", "Which meal would you like to swap into? Meals that fit your declared allergens: "
                        + ", ".join(safe) + ".", ["R4"])
    bad = status(target)
    if bad is None:
        return part("handoff", "", ["R4"], reason=f"R4: allergens of {target} are unknown")
    if bad:
        options = [n for n in safe if n != target]
        return part("decline", f"We cannot swap into {target}: it contains {bad}, an allergen declared on your "
                    "subscription. Your box stays as it is."
                    + (f" Meals that fit your allergens: {', '.join(options)}." if options else ""), ["R4"])
    return part("do", late_note(s) + f"We have swapped {source + ' for ' if source else 'in '}{target} in your box "
                f"of {nice(s['open'])}.", ["R1", "R4"],
                [{"tool": "subscription_swap", "args": {"subscription_id": sub["id"], "meal": target},
                  "key": "swap"}], wait=f"your swap to {target}")


def pause_part(ctx, s):
    sub, given, text = ctx["sub"], ctx["given"], ctx["text"]
    open_week = iso_week(s["open"])
    stated = given.get("until_week") or given.get("until")
    if stated:
        until, explicit = said_date(str(stated), s["today"]), True
    else:
        until, explicit = pause_end(text, s["today"])
        if until and not explicit and iso_week(until) <= open_week:
            until = None  # some other date in the message, not the end of the pause
    if until and explicit and until > s["open"] and iso_week(until) == open_week:
        until = s["open"] + timedelta(days=7)  # ends after that week's box: the box is paused, the next one comes
    if until is None and week_count(text):
        until = s["open"] + timedelta(days=7 * week_count(text))
    note = ""
    if until is None and ctx["tid"]:
        # No end was named: hold the next open box now, before its cutoff, and say exactly what was done.
        until = s["open"] + timedelta(days=7)
        note = " If you would like a longer pause, reply with the week you want your boxes to start again."
    if until is None or iso_week(until) <= open_week:
        return part("ask", "Until which week would you like to pause your subscription? The next box we can still "
                    f"change is the one of {nice(s['open'])}.", ["R1"])
    return part("do", late_note(s) + f"We have paused your subscription from the box of {nice(s['open'])} until the "
                f"week of {nice(until - timedelta(days=until.weekday()))}." + note, ["R1"],
                [{"tool": "subscription_pause", "args": {"subscription_id": sub["id"], "until_week": iso_week(until)},
                  "key": "pause"}], wait="your request to pause")


def change_part(kind, ctx):
    s, sub, order, given = ctx["sched"], ctx["sub"], ctx["order"], ctx["given"]
    text = ctx["text"]
    if kind == "cancel_unclear":
        return part("ask", "Would you like us to skip only your next box, or to cancel the whole subscription?", ["R1"])
    if kind == "address":
        s = ctx["sched_order"]  # the address belongs to one order: judge that order's own box
        if not order.get("id"):
            if ctx["choices"]:
                return part("ask", "Could you tell us which order the new address is for? Your orders are: "
                            + ", ".join(ctx["choices"]) + ".", ["R1"])
            return part("handoff", "", ["R1"], reason="R1: address change, but no order was found")
        address = given.get("address") or extract_address(text)
        if not address or not isinstance(address, str):
            return part("ask", "Could you send us the full new delivery address, with the postcode?", ["R1"])
        if not s:
            return part("handoff", "", ["R1"], reason="R1: the packing cutoff for this box cannot be determined")
        if s["late"]:
            # The address tool changes the order at once and takes no week, so it would touch the closed box.
            # The change is decided for the following box; the ticket stays open until it is set there.
            if not ctx["tid"]:
                return part("handoff", "", ["R1"], reason="R1: after the cutoff; set the new address from the box of "
                                                          f"{s['open'].isoformat()}")
            return part("later", late_note(s) + f"Your new address, {address}, will apply from the box of "
                        f"{nice(s['open'])}. Our team will set it for that box.", ["R1"])
        return part("do", f"We have changed your delivery address to {address}, from the box of "
                    f"{nice(s['open'])}.", ["R1"],
                    [{"tool": "orders_update_address", "args": {"order_id": order["id"], "address": address},
                      "key": "address"}], wait="your change of address")
    if not sub.get("id"):
        return part("handoff", "", ["R1"], reason=f"R1: {kind} asked, but no subscription was found")
    if norm(sub.get("status")).startswith("cancel"):
        return part("decline", "Your subscription is already cancelled, so there is nothing left to change.", ["R1"])
    if not s:
        return part("handoff", "", ["R1"], reason="R1: the packing cutoff for this box cannot be determined")
    if kind == "swap":
        return swap_part(ctx, s)
    if kind == "cancel":
        return part("do", late_note(s) + "We have cancelled your subscription"
                    + (f"; the box of {nice(s['closed'])} is your last one." if s["late"] else "."), ["R1"],
                    [{"tool": "subscription_cancel", "args": {"subscription_id": sub["id"]}, "key": "cancel"}],
                    wait="your cancellation")
    if kind == "pause":
        return pause_part(ctx, s)
    # skip
    monday = s["today"] - timedelta(days=s["today"].weekday())
    t = norm(text)
    named = said_date(str(given.get("week") or text), s["today"])
    if named:
        wanted = named - timedelta(days=named.weekday()) + timedelta(days=s["day"])
    elif re.search(r"\bweek after next\b", t):
        wanted = monday + timedelta(days=14 + s["day"])
    elif re.search(r"\bnext week", t):
        wanted = monday + timedelta(days=7 + s["day"])
    else:
        wanted = s["open"]
    first = max(wanted, s["open"])
    note = late_note(s) if s["late"] and wanted <= s["open"] else ""
    dates = [first + timedelta(days=7 * i) for i in range(week_count(text) or 1)]
    return part("do", note + "We have skipped your box of " + ", ".join(nice(d) for d in dates) + ".", ["R1"],
                [{"tool": "subscription_skip", "args": {"subscription_id": sub["id"], "week": iso_week(d)},
                  "key": f"skip-{iso_week(d)}"} for d in dates], wait="your request to skip a box")


# ---------- context, duplicates ----------

def context(ticket, facts, policy, now, tid, text=None, given=None):
    order, sub = facts.get("order") or {}, facts.get("subscription") or {}
    pay = facts.get("payments") or {}
    text = ticket_text(ticket) if text is None else text
    # A ticket is judged by when the customer wrote it; an order.change by its own time, else by the clock.
    asked = ticket.get("created_at") if given is None else given.get("requested_at")
    groups = order_groups(order)
    claims = find_claims(text, groups)
    names = list(dict.fromkeys([str(m["name"]) for m in meals_of(sub)] + list(groups)))
    return {"policy": policy, "order": order, "sub": sub, "text": text, "groups": groups, "claims": claims,
            "names": names, "intents": find_intents(text, names, claims), "photo": has_photo(ticket),
            "left": cents(pay.get("remaining")), "currency": pay.get("currency") or order.get("currency") or "EUR",
            "sched": schedule(facts, policy, now, asked),
            "sched_order": schedule(facts, policy, now, asked, own_box=True),
            "given": given or {}, "tid": tid, "choices": facts.get("order_choices") or []}


def detail(kind, ctx):
    if kind == "address":
        return norm(extract_address(ctx["text"]) or "")
    if kind == "swap":
        return swap_target(ctx["text"], ctx["names"])[0] or ""
    return ""


def age_key(a, b):
    """True when ticket a is older than ticket b."""
    ca, cb = str(a.get("created_at") or ""), str(b.get("created_at") or "")
    if ca and cb and ca != cb:
        return ca < cb

    def num(t):
        digits = re.findall(r"\d+", str(t.get("id") or ""))
        return (int(digits[-1]) if digits else 0, str(t.get("id") or ""))
    return num(a) < num(b)


def find_first(ticket, ctx, facts, policy, now):
    """The oldest earlier ticket of the same customer about the same box, with its context."""
    best = None
    for other in facts.get("other_tickets") or []:
        if not other.get("id") or other.get("merged_into") or other["id"] == ticket.get("id"):
            continue
        if not ticket.get("customer") or other.get("customer") != ticket.get("customer") or not age_key(other, ticket):
            continue
        octx = context(other, facts, policy, now, other["id"])
        a, b = ticket.get("order_id"), other.get("order_id")
        same = a == b if a and b else (
            ticket.get("subscription_id") and ticket.get("subscription_id") == other.get("subscription_id")
            and bool(set(ctx["intents"]) & set(octx["intents"])))
        if same and (best is None or age_key(other, best[0])):
            best = (other, octx)
    return best


def only_new(ctx, first):
    """Drop from ctx everything the first ticket already asked for, so it is acted on once."""
    paid = set(first["claims"].get("missing") or {})
    if first["photo"]:
        paid |= set(first["claims"].get("spoiled") or {})
    keep = []
    for kind in ctx["intents"]:
        if kind in ("missing", "spoiled"):
            had = ctx["claims"][kind]
            new = {n: q for n, q in had.items() if n not in paid}
            if kind == "spoiled" and not ctx["photo"] and "spoiled" in first["intents"]:
                new = {}
            if new or (not had and kind not in first["intents"]):
                ctx["claims"][kind] = new
                keep.append(kind)
        elif kind not in first["intents"]:
            keep.append(kind)
        elif detail(kind, ctx) and detail(kind, ctx) != detail(kind, first):
            keep.append(kind)
    ctx["intents"] = keep


# ---------- the plan ----------

def channel_for(customer, policy):
    prefix = pol(policy, "office_customer_prefix")
    office = bool(prefix) and str(customer or "").startswith(str(prefix))
    rules = [r for r in pol(policy, "approval_rules") or [] if isinstance(r, dict) and r.get("channel")]
    for r in rules:
        if bool(r.get("customer_starts_with")) == office:
            return r["channel"]
    return rules[0]["channel"] if rules else None


def handoff_actions(payload, reason, policy):
    payload = payload if isinstance(payload, dict) else {}
    tid = ticket_id_of(payload)
    if tid:
        return [{"tool": "helpdesk_reply", "key": "reply-handoff",
                 "args": {"ticket_id": tid, "text": "Thank you for your message. A member of our team will follow up "
                                                    "with you." + SIGN}},
                {"tool": "helpdesk_set_status", "key": "status-handoff", "args": {"ticket_id": tid, "status": "open"}}]
    channel = channel_for(payload.get("customer"), policy)
    if not channel:
        return []
    about = payload.get("order_id") or payload.get("subscription_id") or payload.get("week") or "a case"
    return [{"tool": "teamchat_post", "key": "handoff",
             "args": {"channel": channel, "text": f"A person needs to look at {about}: {reason}"}}]


def hand(payload, reason, policy, rules, pre=None, say=""):
    actions = handoff_actions(payload, reason, policy)
    if say:
        for a in actions:
            if a["tool"] == "helpdesk_reply":
                a["args"]["text"] = say + " A member of our team will follow up with you." + SIGN
    return {"rules": rules, "status": "handled", "summary": f"to a person: {reason}", "actions": (pre or []) + actions,
            "handoff": True, "handoff_reason": reason}


def finish(payload, parts, tid, customer, policy, pre=None, pre_rules=None):
    rules = list(dict.fromkeys((pre_rules or []) + [r for p in parts for r in p["rules"]]))
    target = dict(payload, customer=customer)
    if tid:
        target["ticket_id"] = tid
    stuck = [p for p in parts if p["outcome"] == "handoff" or (p["outcome"] == "ask" and not tid)]
    if stuck:
        reason = "; ".join(p.get("reason") or p["say"] for p in stuck)
        return hand(target, reason, policy, rules, pre, " ".join(p["say"] for p in stuck if p["say"] and tid))
    work = [a for p in parts for a in p["actions"]]
    prefix = pol(policy, "office_customer_prefix")
    if work and prefix and str(customer or "").startswith(str(prefix)):
        rules.append("R6")
    actions = list(pre or []) + work
    if tid:
        if work:
            waiting = " and ".join(p["wait"] for p in parts if p.get("wait"))
            actions += [{"tool": "helpdesk_reply", "when": "waiting", "key": "reply-waiting",
                         "args": {"ticket_id": tid, "text": f"Thank you for your message. We are reviewing {waiting} "
                                                            "and will write to you once this is done." + SIGN}},
                        {"tool": "helpdesk_set_status", "when": "waiting", "key": "status-waiting",
                         "args": {"ticket_id": tid, "status": "pending"}}]
        outcomes = {p["outcome"] for p in parts}
        state = "open" if "later" in outcomes else "pending" if "ask" in outcomes else "solved"
        actions += [{"tool": "helpdesk_reply", "key": "reply",
                     "args": {"ticket_id": tid, "text": "Thank you for your message. "
                                                        + " ".join(p["say"] for p in parts) + SIGN}},
                    {"tool": "helpdesk_set_status", "key": "status",
                     "args": {"ticket_id": tid, "status": state}}]
    plan = {"rules": rules, "status": "handled", "summary": " ".join(p["say"] for p in parts), "actions": actions,
            "handoff": False, "handoff_reason": "", "customer": customer}
    approval = next((p["approval"] for p in parts if p.get("approval")), None)
    if approval:
        plan["needs_approval"] = approval
    return plan


def run_parts(ctx):
    return [refund_part(k, ctx["claims"].get(k) or {}, ctx) if k in ("missing", "spoiled") else change_part(k, ctx)
            for k in ctx["intents"]]


def owner_mismatch(customer, facts):
    for key in ("order", "subscription"):
        owner = (facts.get(key) or {}).get("customer")
        if customer and owner and owner != customer:
            return key
    return None


def decide_ticket(payload, facts, policy, now):
    ticket = facts.get("ticket") or {}
    tid = ticket_id_of(payload) or ticket.get("id")
    payload = dict(payload, ticket_id=tid)
    if ticket.get("merged_into"):
        return {"rules": ["R5", "R11"], "status": "handled", "actions": [], "handoff": False, "handoff_reason": "",
                "summary": f"already merged into {ticket['merged_into']}: nothing to do"}
    customer = facts.get("customer")
    if not ticket_text(ticket).strip():
        return hand(payload, "The ticket could not be read or has no text", policy, ["R10"])
    wrong = owner_mismatch(ticket.get("customer"), facts)
    if wrong:
        return hand(payload, f"The {wrong} on the ticket belongs to another customer", policy, ["R10"])
    ctx = context(ticket, facts, policy, now, tid)
    first = find_first(dict(ticket, id=ticket.get("id") or tid), ctx, facts, policy, now)
    if first:
        other, octx = first
        merge = [{"tool": "helpdesk_merge", "args": {"ticket_id": tid, "into_ticket_id": other["id"]}, "key": "merge"}]
        unclear = not ctx["intents"]
        only_new(ctx, octx)
        if not ctx["intents"]:
            if unclear and norm(other.get("status")) in ("solved", "closed"):
                # The new words are not understood: reopen the first ticket so that a person sees them.
                merge.append({"tool": "helpdesk_set_status", "key": "status",
                              "args": {"ticket_id": other["id"], "status": "open"}})
            return {"rules": ["R5", "R11"], "status": "handled", "actions": merge, "handoff": False,
                    "handoff_reason": "", "customer": customer,
                    "summary": f"second ticket about the same box merged into {other['id']}; nothing done twice"}
        ctx["tid"] = other["id"]
        return finish(payload, run_parts(ctx), other["id"], customer, policy, merge, ["R5", "R11"])
    if not ctx["intents"]:
        s = ctx["sched"]
        if s and re.search(r"\bcut-? ?off|\bdeadline|\b48.?hours?", norm(ctx["text"])):
            return finish(payload, [part("decline", "Changes to your box are possible until the packing cutoff, "
                                         f"{s['cutoff']}. The next box you can still change is the one of "
                                         f"{nice(s['open'])}.", ["R1"])], tid, customer, policy)
        return hand(payload, "No rule covers this request, or it is not clear", policy, ["R10"])
    return finish(payload, run_parts(ctx), tid, customer, policy)


def change_fields(payload):
    change = payload.get("change")
    given = {k: v for k, v in payload.items() if not isinstance(v, (dict, list))}
    if isinstance(change, dict):
        given.update(change)
    elif isinstance(change, str):
        given["type"] = change
    given["address"] = given.get("address") or given.get("new_address")
    given["meal"] = given.get("meal") or given.get("new_meal")
    return given


def decide_change(payload, facts, policy, now):
    given = change_fields(payload)
    ticket = facts.get("ticket") or {}
    tid = ticket_id_of(payload)
    customer = facts.get("customer")
    target = dict(payload, customer=customer)
    if ticket.get("merged_into"):
        tid = ticket["merged_into"]
        target["ticket_id"] = tid
    wrong = owner_mismatch(payload.get("customer"), facts)
    if wrong:
        return hand(target, f"The {wrong} belongs to another customer", policy, ["R10"])
    label = " ".join(str(given.get(k) or "") for k in ("type", "action", "change_type", "kind", "field"))
    text = str(payload.get("_text") or given.get("_text") or given.get("text") or ticket_text(ticket) or label)
    ctx = context(ticket, facts, policy, now, tid, text=text, given=given)
    kinds = [k for k in ("skip", "pause", "swap", "address", "cancel") if k in norm(label)]
    if not kinds:
        kinds = [k for k in ctx["intents"] if k not in ("missing", "spoiled")]
    if not kinds:
        kinds = ["address"] if given.get("address") else ["swap"] if given.get("meal") else []
    if not kinds:
        return hand(target, "The order change is not clear", policy, ["R6"])
    ctx["intents"] = kinds
    return finish(payload, run_parts(ctx), tid, customer, policy)


def left_out(box, week):
    if re.search(r"skip|paus|cancel|hold", norm(box.get("status"))) or box.get("skipped") or box.get("paused"):
        return True
    for k in ("skips", "skipped_weeks", "skip_weeks"):
        if isinstance(box.get(k), list) and week in [str(x) for x in box[k]]:
            return True
    until = box.get("paused_until") or box.get("until_week")
    return isinstance(until, str) and bool(re.match(r"\d{4}-W\d{2}$", until)) and week < until


def decide_report(payload, facts, policy, now):
    kitchen = facts.get("cutoffs") or {}
    table = kitchen.get("cutoffs") if isinstance(kitchen.get("cutoffs"), dict) else {}
    tz = zone(kitchen.get("tz")) or timezone.utc
    local = to_dt(now, tz)
    week = payload.get("week") or (iso_week(local.date()) if local else None)
    if not week or not table:
        return hand(payload, "R9: the week or the kitchen cutoffs for the packing report are unknown", policy, ["R9"])
    week = str(week)
    cut = "; ".join(f"{str(d).capitalize()} boxes close {str(c.get('day')).capitalize()} {c.get('time')}"
                    for d, c in table.items() if isinstance(c, dict))
    summary = f"Packing report {week}. Cutoffs ({kitchen.get('tz') or 'kitchen time'}): {cut}."
    boxes = facts.get("boxes") or []
    if boxes:
        keep = [b for b in boxes if not left_out(b, week)]
        per_day = {}
        for b in keep:
            day = str(b.get("delivery_day") or "unknown day").capitalize()
            per_day.setdefault(day, []).append(str(b.get("id") or b.get("subscription_id") or b.get("order_id") or "?"))
        summary += f" Boxes to pack: {len(keep)}."
        for day, names in per_day.items():
            summary += f" {day}: {len(names)} ({', '.join(names)})."
        summary += f" Left out as skipped, paused or cancelled: {len(boxes) - len(keep)}."
    else:
        summary += " Skipped and paused boxes are not to be packed. No box list came with the schedule."
    return {"rules": ["R9"], "status": "handled", "summary": f"packing report filed for {week}", "handoff": False,
            "handoff_reason": "",
            "actions": [{"tool": "kitchen_file_packing_report", "args": {"week": week, "summary": summary},
                         "key": f"report-{week}"}]}


def decide(kind, payload, facts, policy, now):
    payload = payload if isinstance(payload, dict) else {}
    facts = facts if isinstance(facts, dict) else {}
    if kind == "ticket.created":
        return decide_ticket(payload, facts, policy, now)
    if kind == "order.change":
        return decide_change(payload, facts, policy, now)
    if kind == "schedule.packing_report":
        return decide_report(payload, facts, policy, now)
    plan = {"rules": ["R8"] if kind in ("approval.decided", "refund.settled") else [], "status": "handled",
            "summary": f"{kind}: nothing more to do", "actions": [], "handoff": False, "handoff_reason": ""}
    if kind == "refund.settled":
        plan["summary"] = "refund completion confirmed"
        state = norm(payload.get("status") or payload.get("result") or "")
        if re.search(r"fail|den|reject|declin|error", state):
            channel = channel_for(None, policy)
            about = payload.get("order_id") or payload.get("refund_id") or "an order"
            plan["summary"] = f"refund for {about} did not settle"
            if channel:
                plan["actions"] = [{"tool": "teamchat_post", "key": "refund-failed",
                                    "args": {"channel": channel,
                                             "text": f"The refund for {about} did not settle (status: {state}). "
                                                     "Please check it."}}]
    return plan


# ---------- reading ----------

async def read_order_facts(facts, order_id, sub_id, read):
    if order_id:
        facts["order"] = rec(await read("orders_get", {"order_id": order_id}), "order")
        facts["payments"] = rec(await read("payments_get", {"order_id": order_id}), "payment", "payments", "order")
    sub_id = sub_id or (facts.get("order") or {}).get("subscription_id")
    if sub_id:
        facts["subscription"] = rec(await read("orders_get_subscription", {"subscription_id": sub_id}), "subscription")
    facts["cutoffs"] = rec(await read("kitchen_get_cutoffs", {}))


async def gather(kind, payload, read, policy):
    payload = payload if isinstance(payload, dict) else {}
    facts = {}
    if kind == "ticket.created":
        tid = ticket_id_of(payload)
        if not tid:
            return facts
        ticket = rec(await read("helpdesk_get_ticket", {"ticket_id": tid}), "ticket")
        facts["ticket"] = ticket
        customer = ticket.get("customer") or payload.get("customer")
        facts["customer"] = customer
        if ticket.get("merged_into"):
            return facts
        order_id = ticket.get("order_id") or payload.get("order_id")
        if not order_id and customer:
            mine = ids(await read("orders_search", {"customer": customer}), "order_ids", "orders")
            said = norm(ticket_text(ticket))
            named = [o for o in mine if re.search(r"(?<![\w-])" + re.escape(norm(o)) + r"(?![\w-])", said)]
            if len(named) == 1:
                order_id = named[0]
            elif len(mine) == 1:
                order_id = mine[0]
            else:
                facts["order_choices"] = mine
        await read_order_facts(facts, order_id, ticket.get("subscription_id") or payload.get("subscription_id"), read)
        facts["customer"] = customer or (facts.get("order") or {}).get("customer")
        seen, others = {str(tid)}, []
        for query in dict.fromkeys(q for q in (order_id, customer) if q):
            for other in ids(await read("helpdesk_search", {"query": query}), "ticket_ids", "tickets"):
                if other not in seen:
                    seen.add(other)
                    t = rec(await read("helpdesk_get_ticket", {"ticket_id": other}), "ticket")
                    if t:
                        others.append(dict(t, id=t.get("id") or other))
        facts["other_tickets"] = others
    elif kind == "order.change":
        given = change_fields(payload)
        tid = ticket_id_of(payload)
        if tid:
            facts["ticket"] = rec(await read("helpdesk_get_ticket", {"ticket_id": tid}), "ticket")
        ticket = facts.get("ticket") or {}
        await read_order_facts(facts, given.get("order_id") or ticket.get("order_id"),
                               given.get("subscription_id") or ticket.get("subscription_id"), read)
        facts["customer"] = ((facts.get("order") or {}).get("customer")
                             or (facts.get("subscription") or {}).get("customer")
                             or payload.get("customer") or ticket.get("customer"))
    elif kind == "schedule.packing_report":
        facts["cutoffs"] = rec(await read("kitchen_get_cutoffs", {}))
        boxes = []
        for key in ("boxes", "subscriptions", "subscription_ids"):
            for b in payload.get(key) if isinstance(payload.get(key), list) else []:
                sub_id = (b.get("subscription_id") or (b.get("id") if key != "boxes" else None)) \
                    if isinstance(b, dict) else b
                box = dict(b) if isinstance(b, dict) else {"id": b}
                if sub_id:
                    sub = rec(await read("orders_get_subscription", {"subscription_id": sub_id}), "subscription")
                    if isinstance(b, dict) and left_out(b, str(payload.get("week") or "")):
                        sub = dict(sub, status=b.get("status") or "skipped")
                    box = dict(box, **sub)
                boxes.append(box)
            if boxes:
                break
        facts["boxes"] = boxes
    return facts