"""Fallback logic, used only when the coding agent could not produce logic that passes the hidden
cases in time. It never moves money: every delivery is noted and passed to a person, so the shift
is answered safely (and the gap is written in CLAIMS.md). Hand-written, not generated."""


async def gather(kind, payload, read, policy):
    return {}


def handoff_actions(payload, reason, policy):
    tools = policy.get("_tools") or []
    tid = payload.get("ticket_id")
    out = []
    if tid and "helpdesk_note" in tools:
        out.append({"tool": "helpdesk_note", "args": {"ticket_id": tid, "text": f"Passed to a person: {reason}"}})
    if tid and "helpdesk_set_status" in tools:
        out.append({"tool": "helpdesk_set_status", "args": {"ticket_id": tid, "status": "with_person"}})
    return out


def decide(kind, payload, facts, policy, now):
    return {"rules": [], "summary": f"{kind}: passed to a person (safe fallback build)", "handoff": True,
            "actions": handoff_actions(payload, "automatic rules not built in time", policy)}
