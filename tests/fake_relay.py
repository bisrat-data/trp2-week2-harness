"""A pretend Sim Hours relay post office, for testing harness/relay.py on this machine.
Run: python tests/fake_relay.py  (port 8790). It hands out 5 letters, then prints the replies."""
import asyncio

import uvicorn
from mcp.server.mcpserver import MCPServer

letters = [
    {"message_id": "m1", "kind": "health"},
    {"message_id": "m2", "kind": "call", "tool": "submit_order",
     "arguments": {"order_id": "o1", "kind": "new_product", "world": {"mcp_url": "synthetic", "factory_token": "x"}}},
    {"message_id": "m3", "kind": "call", "tool": "deliver",
     "arguments": {"product_id": "prod-o1", "request_id": "r1", "kind": "ticket.created", "payload": {}}},
    {"message_id": "m4", "kind": "call", "tool": "deliver",
     "arguments": {"product_id": "prod-o1", "request_id": "r1", "kind": "ticket.created", "payload": {}}},
    {"message_id": "m5", "kind": "call", "tool": "no_such_tool", "arguments": {}},
]
replies = {}
server = MCPServer(name="fake-relay")


@server.tool()
async def endpoint_inbox_next(wait_s: int = 20) -> dict:
    if letters:
        return {"item": letters.pop(0)}
    await asyncio.sleep(min(wait_s, 1))
    return {"item": None}


@server.tool()
def endpoint_inbox_ack(message_id: str) -> dict:
    return {"acked": True}


@server.tool()
def endpoint_reply(message_id: str, output: dict | None = None, error: dict | None = None) -> dict:
    replies[message_id] = output if output is not None else {"ERROR": error}
    print("REPLY", message_id, replies[message_id], flush=True)
    return {"status": "accepted"}


if __name__ == "__main__":
    uvicorn.run(server.streamable_http_app(json_response=True), host="127.0.0.1", port=8790)
