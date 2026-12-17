"""One row per delivery of a run, read ONLY from the run's evidence files (no guessing).

    python tests/delivery_table.py evidence/halden-run-4 relay-2026-12-16-2017.log 01a27fdd > docs/RUN4-DELIVERIES.md
    python tests/delivery_table.py evidence/halden-run-4 relay-2026-12-16-2017.log 01a27fdd phone > docs/RUN4-DELIVERIES-phone.md

Sources:
  relay log      -> when each deliver letter was picked up, its deadline, when our reply was accepted
  world-calls    -> the customer's words (helpdesk_get_ticket) and every tool call, in order, with times
  decisions.jsonl-> the decision, the rules, the policy version, approvals carried out later
Times are shown in EAT (the laptop clock the relay log uses).
"""
import collections
import datetime as dt
import glob
import json
import re
import sys

EAT = dt.timezone(dt.timedelta(hours=3))


def hms(epoch: float) -> str:
    return dt.datetime.fromtimestamp(epoch, EAT).strftime("%H:%M:%S")


def log_epoch(line: str) -> float:
    t = dt.datetime.strptime(line[:23], "%Y-%m-%d %H:%M:%S,%f").replace(tzinfo=EAT)
    return t.timestamp()


def read_letters(log_path: str) -> list[dict]:
    letters, by_id = [], {}
    for line in open(log_path):
        m = re.search(r"PICKED message_id=(\S+) kind=(\w+) age=(\d+) ms \(deadline_ms=(\d+)\)", line)
        if m:
            by_id[m[1]] = {"msg": m[1], "kind": m[2], "picked": log_epoch(line), "deadline": int(m[4]) / 1000}
            continue
        m = re.search(r"CALL tool=(\w+) ids=(\{.*\})", line)
        if m and letters_last(by_id):
            letter = letters_last(by_id)
            letter["tool"] = m[1]
            ids = re.findall(r"'(\w+)': '([^']*)'", m[2])
            letter.update({k: v for k, v in ids})
            continue
        m = re.search(r"REPLIED message_id=(\S+) -> (\w+) age=(\d+) ms", line)
        if m and m[1] in by_id:
            letter = by_id[m[1]]
            letter.update(replied=log_epoch(line), answer=m[2], age_ms=int(m[3]))
            letters.append(letter)
    return letters


def letters_last(by_id: dict):
    return list(by_id.values())[-1] if by_id else None


def main(evidence: str, log_name: str, run: str, layout: str = "table") -> None:
    phone = layout == "phone"
    letters = [l for l in read_letters(f"{evidence}/{log_name}") if l.get("tool") == "deliver"]
    calls = []
    for f in glob.glob(f"{evidence}/orders-work/halden-*_{run}*/world-calls.jsonl"):
        calls += [json.loads(x) for x in open(f)]
    calls = [c for c in calls if c.get("role") == "app"]
    calls.sort(key=lambda c: c["at"])
    decisions = collections.defaultdict(list)
    approvals = collections.defaultdict(list)
    for f in glob.glob(f"{evidence}/deploy/*{run}*/data/decisions.jsonl"):
        for x in open(f):
            d = json.loads(x)
            (approvals if "approval_id" in d else decisions)[d["ticket_id"]].append(d)

    def ticket_of(c):
        a = c.get("args") or {}
        if a.get("ticket_id"):
            return a["ticket_id"]
        key = str(a.get("idempotency_key") or a.get("subject") or "")
        m = re.match(r"(TK-\d+)", key)
        if m:
            return m[1]
        oid = str(a.get("order_id") or "")
        return "TK-" + oid[3:] if oid.startswith("HO-") else ""

    words = {}
    for c in calls:
        if c["tool"] == "helpdesk_get_ticket":
            resp = ((c["result"].get("data") or {}).get("response") or {})
            words.setdefault(c["args"].get("ticket_id"), resp.get("text") or (resp.get("ticket") or {}).get("text", ""))

    print(f"# Run {run}: every delivery, from the run files\n")
    print(f"Made by `tests/delivery_table.py` from `{evidence}` (relay log, world-calls.jsonl, decisions.jsonl). "
          "Times are EAT. \"In time\" = our reply was accepted before the letter's deadline.\n")
    if not phone:
        print("| # | Ticket | Customer said | Decision (rules) | Ver | Tool calls in order | Picked → replied | Took | In time |")
        print("|---|---|---|---|---|---|---|---|---|")
    seen_count = collections.Counter()
    misses = []
    late = 0
    for n, l in enumerate(letters, 1):
        rid = l.get("request_id", "?")
        m = re.search(r"TK-\d+", rid)
        tk = m[0] if m else rid
        repeat = rid != tk          # Sim Hours re-delivers a ticket with a new request_id ("again-TK-117")
        seen_count[tk] += 1
        start, end = l["picked"], l["replied"]
        mine = [c for c in calls if ticket_of(c) == tk and start - 1 <= c["at"] <= end + 1]
        tools = ", ".join(c["tool"].replace("helpdesk_", "hd.").replace("payments_", "pay.").replace("teamchat_", "chat.")
                          for c in mine) or "(none: first answer returned)"
        ds = [d for d in decisions.get(tk, []) if start - 1 <= d["at"] <= end + 1]
        if ds:
            d = ds[-1]["decision"]
            dec = (f"{d['outcome']} ({', '.join(d['rules'])})" + ("; asked approval" if d.get("needs_approval") else "")
                   + (f": {d['note']}" if d.get("note") else "")).replace("|", "/")[:120]
            ver = ds[-1]["policy_version"]
        else:
            dec, ver = ("RE-DELIVERY: first answer returned, nothing done twice" if repeat else "no decision row"), ""
        ok = end <= l["deadline"] and l["answer"] == "accepted"
        late += not ok
        if not ok:
            misses.append((n, tk, start, end, mine))
        said = (words.get(tk) or "").replace("|", "/")[:90]
        if phone:
            print(f"**{n}. {tk}** ({hms(start)}, {l['age_ms']/1000:.0f} s, {'in time' if ok else '**LATE**'})  ")
            if said:
                print(f"Customer: \"{said}\"  ")
            print(f"Decision: {dec}{f' (v{ver})' if ver else ''}  ")
            print(f"Calls: {tools}\n")
        else:
            print(f"| {n} | {tk} | {said} | {dec} | {ver} | {tools} | {hms(start)} → {hms(end)} | {l['age_ms']/1000:.1f} s | "
                  f"{'yes' if ok else '**NO**'} |")
    print(f"\n**Totals (counted by the script):** {len(letters)} deliver letters, "
          f"{len(seen_count)} different tickets ({sum(seen_count.values()) - len(seen_count)} were re-deliveries), "
          f"{len(letters) - late} replied in time, {late} not in time.\n")
    if misses:
        print("## Why the late ones were late (each world call: start time, seconds it took, result)\n")
        print("Our front door stops waiting after 50 s (the contract allows 60 s), so these replies went back "
              "as errors. The world's own answers were slow: each call below shows how long the world took.\n")
        for n, tk, start, end, mine in misses:
            steps = "; ".join(f"{hms(c['at'])} {c['tool']} {c.get('seconds', 0):.1f} s "
                              f"{((c['result'].get('data') or {}).get('status') or 'ok') if isinstance(c['result'], dict) else ''}"
                              for c in mine)
            print(f"- **#{n} {tk}** picked {hms(start)}, cut off {hms(end)}: {steps}")
        print()
    if approvals:
        print("## Approvals carried out later (big refunds, after a person said yes)\n")
        print("| Ticket | Approval | Result | At |")
        print("|---|---|---|---|")
        for tk, rows in sorted(approvals.items()):
            for a in rows:
                print(f"| {tk} | {a['approval_id']} | {a['result']} | {hms(a['at'])} |")


if __name__ == "__main__":
    main(*sys.argv[1:5])
