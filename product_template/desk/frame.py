"""The fixed frame of every product the harness builds for a NEW client (Friday).

Construction picture: the coding agent designs the rooms (logic.py: what to read, what to decide);
this frame is the structure and the safety systems that every building gets, written and tested by
hand, never by the agent:
  * it reads the world only through READ tools and changes it only through the actions decide()
    returns, after checking each one (guard): the tool exists, it is a write tool, money is within
    the policy limit or waits for approval;
  * every write carries an idempotency key built from the delivery's subject ("TK-7:refund:0"),
    so a repeat or a retry can never act twice; a re-delivered subject returns its first answer;
  * temporary failures (503, timeout) are retried, then the delivery is deferred (retry_later);
  * a refusal it did not expect hands the case to a person with a note, and moves no money;
  * above-limit money goes to team chat for approval and is carried out once, after "approved".

logic.py (generated) must define:
  async def gather(kind, payload, read, policy) -> dict      # facts, using read(tool, args) only
  def decide(kind, payload, facts, policy, now) -> dict       # the plan, no I/O
Customer words: every dict in a read answer that has words (text, body, message, description, content,
subject) also carries them all joined under "_text". Read the customer's words from "_text".
The plan: {"rules": ["R1"], "status": "handled" | "deferred", "summary": str,
           "actions": [{"tool": str, "args": dict, "money_cents": int (optional), "key": str (optional)}],
           "handoff": bool, "handoff_reason": str}
"""

import asyncio
import json
import logging
import os
import re
import time

log = logging.getLogger("desk")

RETRY_DELAYS = (0.5, 1, 2, 4)
READ_VERBS = {"get", "list", "find", "search", "read", "view", "query", "lookup", "fetch", "check", "count", "customer"}
TEMPORARY = ("503", "unavailable", "timeout", "temporar", "try again", "rate_limit", "429")


class Refused(Exception):
    pass


class ServiceDown(Exception):
    pass


def is_read_tool(name: str) -> bool:
    """service_verb_rest: payments_get_order -> "get" (read); helpdesk_set_status -> "set" (write)."""
    short = name.split(".")[-1].split("__")[-1]
    parts = short.split("_")
    verb = parts[1] if len(parts) > 1 else parts[0]
    return verb in READ_VERBS


MONEY_VERBS = ("refund", "credit", "charge", "payout", "compensat", "reimburs", "transfer", "pay")
AMOUNT_FIELDS = ("amount_cents", "amount", "cents", "value_cents", "total_cents")


def is_money_tool(name: str) -> bool:
    """payments_refund_line, billing_issue_credit, ... (the verb part, never the service name)."""
    short = name.split(".")[-1].split("__")[-1]
    rest = "_".join(short.split("_")[1:]) or short
    return not is_read_tool(name) and any(v in rest for v in MONEY_VERBS)


def money_of(tool: str, args: dict, declared=None) -> int:
    """The cents an action moves. Declared money_cents wins; otherwise, for a money tool, the amount
    argument counts (17 Dec rehearsal: generated code called payments_refund_line without money_cents,
    so the old frame counted $0 and skipped the approval check). A non-whole amount is refused."""
    if declared is not None:
        return declared
    if not is_money_tool(tool):
        return 0
    for field in AMOUNT_FIELDS:
        if field in args:
            value = args[field]
            if isinstance(value, float) and value.is_integer():
                value = int(value)   # 9500.0 is whole cents; 95.5 is not
                args[field] = value
            if isinstance(value, bool) or not isinstance(value, int):
                raise Refused(f"{tool}: amount {value!r} is not whole cents")
            return value
    return 0


def unwrap(result):
    """{"ok", "data": {"status", "response"}} -> response; anything else as it is."""
    if isinstance(result, dict) and isinstance(result.get("data"), dict):
        d = result["data"]
        return d.get("response", d)
    return result


TEXT_FIELDS = ("subject", "text", "body", "message", "description", "content")
TEXT_ALIASES = ("text", "body", "message")


def with_words(answer, depth: int = 0):
    """18 Dec rehearsal 5: the world put the customer's words in "text"; the builder read "subject" and
    "body" (the inspector's guess), found nothing and sent every ticket to a person. Every read answer
    now carries the words under "_text", and "text"/"body"/"message" are filled in when missing, so a
    guessed field name still finds them. Only adds keys; never changes or removes the world's own."""
    if depth > 3:
        return answer
    if isinstance(answer, list):
        return [with_words(x, depth + 1) for x in answer]
    if not isinstance(answer, dict):
        return answer
    out = {k: with_words(v, depth + 1) if isinstance(v, (dict, list)) else v for k, v in answer.items()}
    words = list(dict.fromkeys(v.strip() for k in TEXT_FIELDS
                               if isinstance(v := answer.get(k), str) and v.strip()))
    if words:
        joined = "\n".join(words)
        out.setdefault("_text", joined)
        for k in TEXT_ALIASES:
            if not (isinstance(out.get(k), str) and out[k].strip()):
                out[k] = joined
    return out


def error_text(result) -> str:
    if not isinstance(result, dict):
        return ""
    if result.get("error") not in (None, "", {}):
        return json.dumps(result["error"])[:300].lower()
    if result.get("ok") is False:
        return json.dumps(result)[:300].lower()
    d = result.get("data")
    if isinstance(d, dict):
        if d.get("status") not in (None, "ok"):
            return json.dumps({"status": d.get("status"), "response": d.get("response")})[:300].lower()
        inner = d.get("response")
        if isinstance(inner, dict) and inner.get("error") not in (None, "", {}):
            return json.dumps(inner)[:300].lower()
    return ""


def subject_of(kind: str, payload: dict, request_id: str) -> str:
    for k in ("ticket_id", "order_id", "subscription_id", "job_id", "case_id", "id"):
        if payload.get(k):
            extra = payload.get("week") or payload.get("date") or ""
            return f"{payload[k]}{':' + str(extra) if extra else ''}"
    if payload.get("job"):
        return f"{payload['job']}:{payload.get('week') or payload.get('date') or request_id}"
    return request_id


class Desk:
    def __init__(self, call, tools: dict, logic, policy: dict, data_dir: str):
        """call(tool, args) -> world answer; tools {name: properties}; logic = the generated module."""
        self._call, self.tools, self.logic, self.policy = call, tools or {}, logic, policy
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)

    # ---------------------------------------------------------------- memory files
    def _load(self, name: str) -> dict:
        try:
            with open(os.path.join(self.data_dir, name)) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _save(self, name: str, value: dict) -> None:
        path = os.path.join(self.data_dir, name)
        with open(path + ".tmp", "w") as f:
            json.dump(value, f, indent=2, default=str)
        os.replace(path + ".tmp", path)

    def _record(self, entry: dict) -> None:
        entry["at"] = time.time()
        with open(os.path.join(self.data_dir, "decisions.jsonl"), "a") as f:
            f.write(json.dumps(entry, default=str) + "\n")

    # ---------------------------------------------------------------- calls
    async def call(self, tool: str, args: dict, retry: bool = True):
        if self.tools and tool not in self.tools:
            raise Refused(f"{tool}: this world has no such tool")
        allowed = self.tools.get(tool)
        if allowed:
            args = {k: v for k, v in args.items() if k in allowed}
        last = ""
        for delay in ((0, *RETRY_DELAYS) if retry else (0,)):
            if delay:
                await asyncio.sleep(delay)
            try:
                result = await self._call(tool, args)
            except Exception as exc:
                last = f"{type(exc).__name__}: {exc}"
                continue
            err = error_text(result)
            if not err:
                return unwrap(result)
            last = err
            if any(w in err for w in TEMPORARY):
                continue
            raise Refused(f"{tool}: {err}")
        raise ServiceDown(f"{tool}: {last}")

    async def read(self, tool: str, args: dict):
        if not is_read_tool(tool):
            raise Refused(f"{tool} is not a read tool; gather() may only read")
        return with_words(await self.call(tool, args))

    # ---------------------------------------------------------------- entry point
    async def handle(self, kind: str, payload: dict, now: str, request_id: str) -> dict:
        if kind == "approval.decided":
            return await self.on_approval(payload)
        if kind == "approvals.sweep":
            return await self.sweep_approvals()
        if kind.endswith(".settled") or kind.startswith("webhook."):
            self._record({"kind": kind, "payload": payload})
            return {"status": "handled", "summary": f"{kind} noted"}
        subject = subject_of(kind, payload, request_id)
        done = self._load("finished.json")
        if subject in done:
            return {**done[subject], "summary": f"already answered: {done[subject]['summary']}"[:500]}
        try:
            facts = await self.logic.gather(kind, payload, self.read, self.policy)
            plan = self.logic.decide(kind, payload, facts, self.policy, now) or {}
            self._record({"subject": subject, "kind": kind, "payload": payload, "facts": facts, "plan": plan})
            answer = await self.carry_out(subject, plan)
        except ServiceDown as exc:
            return {"status": "deferred", "retry_later": True, "summary": f"service unavailable: {str(exc)[:150]}"}
        except Refused as exc:
            answer = await self.to_person(subject, payload, f"automatic handling stopped: {exc}")
        except Exception as exc:  # a bug in generated logic must never move money: hand it over
            log.exception("logic failed for %s", subject)
            answer = await self.to_person(subject, payload, f"logic error {type(exc).__name__}: {str(exc)[:150]}")
        if answer.get("status") != "deferred" or not answer.get("retry_later"):
            done[subject] = {"status": answer["status"], "summary": answer["summary"]}
            self._save("finished.json", done)
        return answer

    # ---------------------------------------------------------------- guard + execute
    def guard(self, plan: dict) -> list[dict]:
        actions = []
        for a in plan.get("actions") or []:
            tool = str(a.get("tool") or "")
            if not tool or (self.tools and tool not in self.tools):
                raise Refused(f"plan uses unknown tool {tool!r}")
            if is_read_tool(tool):
                continue  # reads belong in gather(); nothing to execute
            money = a.get("money_cents")
            if money is not None and (isinstance(money, bool) or not isinstance(money, int) or money < 0):
                raise Refused(f"bad money amount {money!r} for {tool}")
            if tool.endswith("request_approval"):
                continue  # approvals are the frame's job (carry_out); the plan's own request is ignored
            args = dict(a.get("args") or {})
            money = money_of(tool, args, money)
            if money < 0:
                raise Refused(f"bad money amount {money!r} for {tool}")
            actions.append({"tool": tool, "args": args, "money_cents": money or None, "key": a.get("key"),
                            "when": a.get("when") or "after"})
        return actions

    async def carry_out(self, subject: str, plan: dict) -> dict:
        actions = self.guard(plan)
        limit = self.policy.get("approval_limit_cents")
        money_total = sum(a["money_cents"] or 0 for a in actions)
        wants = plan.get("needs_approval") or any(str(a.get("tool", "")).endswith("request_approval")
                                                  for a in plan.get("actions") or [])
        over = limit is not None and money_total > int(limit)
        if (over or (wants and money_total)) and not plan.get("approved"):
            answer = await self.ask_approval(subject, plan, actions, money_total)
            waiting = [a for a in actions if a["when"] == "waiting" and not a["money_cents"]]
            if waiting:   # e.g. note + "your refund is being reviewed"; never money
                done = await self.execute(subject + ":waiting", waiting)
                answer["summary"] = f"{answer['summary']}; meanwhile: {'; '.join(done)}"[:500]
            return answer
        done = await self.execute(subject, [a for a in actions if a["when"] != "waiting"])
        status = plan.get("status") or "handled"
        return {"status": status, "summary": f"{plan.get('summary', '')} ({', '.join(plan.get('rules') or [])}) "
                                             f"done: {'; '.join(done) or 'nothing'}"[:500]}

    async def execute(self, subject: str, actions: list[dict]) -> list[str]:
        done = []
        # money first, messages last: a refused message never stops a payment that is due
        order = sorted(range(len(actions)), key=lambda i: 0 if actions[i]["money_cents"] else 1)
        for i in order:
            a = actions[i]
            args = dict(a["args"])
            key = f"{subject}:{a['tool']}:{a['key'] or i}"
            if not self.tools or "idempotency_key" in (self.tools.get(a["tool"]) or {}):
                args.setdefault("idempotency_key", key)
            claim = os.path.join(self.data_dir, "sent", re.sub(r"[^A-Za-z0-9_.:-]", "_", key))
            os.makedirs(os.path.dirname(claim), exist_ok=True)
            if os.path.exists(claim):   # this exact write already went out (tools without keys too)
                done.append(f"{a['tool']} (already done)")
                continue
            try:
                await self.call(a["tool"], args)
            except Refused as exc:
                if a["money_cents"]:
                    raise
                log.warning("message step refused: %s", exc)
                done.append(f"{a['tool']} refused")
                continue
            open(claim, "w").close()
            done.append(a["tool"] + (f" {a['money_cents']}c" if a["money_cents"] else ""))
        return done

    async def to_person(self, subject: str, payload: dict, reason: str) -> dict:
        hook = getattr(self.logic, "handoff_actions", None)
        if hook:
            try:
                await self.execute(subject, self.guard({"actions": hook(payload, reason, self.policy)}))
            except Exception as exc:
                log.warning("hand-off actions failed for %s: %s", subject, exc)
        return {"status": "handled", "summary": f"passed to a person, no money moved ({reason[:200]})"}

    # ---------------------------------------------------------------- approvals
    async def ask_approval(self, subject: str, plan: dict, actions: list, amount: int) -> dict:
        tool = next((t for t in self.tools if t.endswith("request_approval")), "teamchat_request_approval")
        args = {"amount": amount, "subject": subject, "reason": f"{', '.join(plan.get('rules') or [])}: "
                f"{plan.get('summary', '')}"[:300], "channel": self.policy.get("approval_channel", ""),
                "idempotency_key": f"{subject}:approval"}
        answer = await self.call(tool, args)
        approval_id = str((answer or {}).get("approval_id") or subject)
        pending = self._load("pending-approvals.json")
        pending[approval_id] = {"subject": subject, "plan": plan, "done": False}
        self._save("pending-approvals.json", pending)
        return {"status": "deferred", "summary": f"{amount}c waits for approval {approval_id}"}

    async def on_approval(self, data: dict) -> dict:
        data = data.get("data", data)
        approval_id = str(data.get("approval_id") or "")
        pending = self._load("pending-approvals.json")
        entry = pending.get(approval_id)
        if not entry or entry.get("done"):
            return {"status": "handled", "summary": f"approval {approval_id}: nothing to do"}
        claim = os.path.join(self.data_dir, f"approval-{approval_id}.claim")
        try:
            os.close(os.open(claim, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        except FileExistsError:
            return {"status": "handled", "summary": f"approval {approval_id} is being carried out already"}
        word = str(data.get("decision") or data.get("status") or "").lower()
        try:
            if word.startswith("approv"):
                answer = await self.carry_out(entry["subject"], {**entry["plan"], "approved": True})
            else:
                answer = await self.to_person(entry["subject"], {}, f"approval {approval_id} {word or 'not approved'}")
        except ServiceDown as exc:
            # Give the claim back, or an outage here would lose an approved payment for good. Trying
            # again cannot pay twice: every write has a fixed key and finished writes are remembered.
            os.remove(claim)
            return {"status": "deferred", "retry_later": True, "summary": f"service unavailable: {str(exc)[:150]}"}
        entry["done"] = True
        pending[approval_id] = entry
        self._save("pending-approvals.json", pending)
        return answer

    async def sweep_approvals(self) -> dict:
        tool = next((t for t in self.tools if t.endswith("get_approval")), None)
        if not tool:
            return {"status": "handled", "summary": "no approval lookup tool"}
        out = []
        for approval_id, entry in self._load("pending-approvals.json").items():
            if entry.get("done"):
                continue
            answer = await self.call(tool, {"approval_id": approval_id})
            word = str((answer or {}).get("decision") or (answer or {}).get("status") or "").lower()
            if word.startswith(("approv", "reject", "declin", "denied")):
                out.append((await self.on_approval({"approval_id": approval_id, "decision": word}))["summary"])
        return {"status": "handled", "summary": "; ".join(out) or "nothing decided yet"}
