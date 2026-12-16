"""World client: how the harness talks to the client's world (Sim Hours) during an order.

Construction picture: the site engineer's phone and notebook. With the factory token we may
read the brief (view), interview the client's people (ask_person), use the PRACTICE copy of the
services, and report releases (mark_build_complete, report_change_live). The app token is for
the LIVE services in the shift.

Every call is written to runs/<order_id>/world-calls.jsonl with tokens hidden, and the exact
tool list for each token is saved on first contact, because tools/list is the official schema.
"""

import json
import logging
import os
import time
from contextlib import asynccontextmanager

import httpx2 as httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

log = logging.getLogger("world")


def run_folder(order_id: str) -> str:
    base = os.path.join(os.environ.get("SIMHOURS_WORKDIR", "runs"), "orders-work")
    name = "".join(c if c.isalnum() or c in "-_" else "_" for c in order_id)
    path = os.path.join(base, name)
    os.makedirs(path, exist_ok=True)
    return path


def is_error(result) -> bool:
    """Sim Hours answers carry "error": null when all is well, so the key alone means nothing."""
    return isinstance(result, dict) and (result.get("error") not in (None, "", {}) or result.get("ok") is False)


def result_to_dict(result) -> dict:
    """MCP tool result -> plain dict (structured content first, else JSON text, else raw text)."""
    data = getattr(result, "structured_content", None)
    if data is None:
        texts = [getattr(p, "text", "") for p in (result.content or []) if getattr(p, "text", None)]
        joined = "\n".join(texts)
        try:
            data = json.loads(joined) if joined else {}
        except ValueError:
            data = {"text": joined}
    if getattr(result, "is_error", False):
        return {"error": data}
    return data if isinstance(data, dict) else {"result": data}


class World:
    """One open conversation with the world under one token ("factory" or "app")."""

    def __init__(self, session: ClientSession, order_id: str, role: str):
        self.session, self.order_id, self.role = session, order_id, role
        self.folder = run_folder(order_id)

    async def save_tool_list(self) -> list[dict]:
        tools = await self.session.list_tools()
        listing = [{"name": t.name, "description": t.description, "input_schema": t.input_schema}
                   for t in tools.tools]
        with open(os.path.join(self.folder, f"tools-{self.role}.json"), "w") as f:
            json.dump(listing, f, indent=2)
        log.info("world tools (%s): %s", self.role, [t["name"] for t in listing])
        return listing

    async def call(self, tool: str, args: dict | None = None) -> dict:
        started = time.time()
        result = result_to_dict(await self.session.call_tool(tool, args or {}))
        record = {"at": started, "seconds": round(time.time() - started, 3), "role": self.role,
                  "tool": tool, "args": args or {}, "result": result}
        with open(os.path.join(self.folder, "world-calls.jsonl"), "a") as f:
            f.write(json.dumps(record) + "\n")
        log.info("world %s %s -> %s", self.role, tool,
                 f"ERROR {json.dumps(result)[:300]}" if is_error(result) else "ok")
        return result


@asynccontextmanager
async def open_world(world: dict, order_id: str, role: str = "factory"):
    """Usage: async with open_world(order["world"], order_id, "factory") as w: await w.call("view")"""
    token = world.get(f"{role}_token", "")
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(headers=headers, timeout=httpx.Timeout(60.0)) as http:
        async with streamable_http_client(world["mcp_url"], http_client=http) as (read, write, *_):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield World(session, order_id, role)
