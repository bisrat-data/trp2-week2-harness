"""A pretend Sim Hours relay post office, for testing harness/relay.py on this machine.
Each call takes LATENCY seconds (like a slow network). It drops a burst of letters at once and
prints how long each one took from 'sent' to 'replied'. Run: python tests/fake_relay.py"""
import asyncio
import time

import uvicorn
from mcp.server.mcpserver import MCPServer

LATENCY = 1.0
sent_at = {}
burst = [{"message_id": f"m{i}", "kind": "call", "tool": "deliver",
          "arguments": {"product_id": "p", "request_id": f"r{i}", "kind": "ticket.created", "payload": {}}}
         for i in range(8)]
burst.insert(5, {"message_id": "health", "kind": "health"})
burst += [
    {"message_id": "o1", "kind": "call", "tool": "submit_order", "arguments": {"order_id": "A", "world": {}}},
    {"message_id": "o2", "kind": "call", "tool": "submit_order", "arguments": {"order_id": "A", "world": {}}},
]
letters = []
server = MCPServer(name="fake-relay")


@server.tool()
async def endpoint_inbox_next(wait_s: int = 20) -> dict:
    await asyncio.sleep(LATENCY / 2)
    if not letters and burst:  # first poll: everything arrives at once
        now = time.time()
        for b in burst:
            sent_at[b["message_id"]] = now
        letters.extend(burst)
        burst.clear()
    if letters:
        item = letters.pop(0)
        await asyncio.sleep(LATENCY / 2)
        return {"item": item}
    await asyncio.sleep(min(wait_s, 2))
    return {"item": None}


@server.tool()
async def endpoint_inbox_ack(message_id: str) -> dict:
    await asyncio.sleep(LATENCY)
    return {"acked": True}


@server.tool()
async def endpoint_reply(message_id: str, output: dict | None = None, error: dict | None = None) -> dict:
    await asyncio.sleep(LATENCY / 2)
    print(f"REPLY {message_id:7s} after {time.time() - sent_at[message_id]:4.1f} s  {output or error}", flush=True)
    return {"status": "accepted"}


if __name__ == "__main__":
    uvicorn.run(server.streamable_http_app(json_response=True), host="127.0.0.1", port=8790)
