"""A pretend Sim Hours world (port 8791) for testing the pipeline without spending a run."""
import json

import uvicorn
from mcp.server.mcpserver import MCPServer

server = MCPServer(name="fake-world")
calls = []


@server.tool()
def view() -> dict:
    return {"brief": "Sell outdoor gear; refund desk.", "phase": "order", "virtual_now": "2026-12-14T09:00:00Z",
            "people": [
                {"id": "rosa", "display_name": "Rosa Mendes", "role": "head of ops",
                 "suggested_questions": ["What does success look like?", "What goes to a person?"]},
                {"id": "sam", "display_name": "Sam Okoro", "role": "IT",
                 "suggested_questions": ["Which systems?", "How do retries work?", "Approvals?", "Extra one"]}]}


@server.tool()
def ask_person(persona_id: str, question: str) -> dict:
    calls.append(("ask", persona_id, question))
    return {"answer": f"{persona_id} answers: ...about '{question}'"}


@server.tool()
def mark_build_complete(order_id: str, release: dict) -> dict:
    print("MARK", order_id, json.dumps(release), flush=True)
    return {"order_id": order_id, "product_id": release.get("product_id"), "version": release["version"],
            "seq": 1, "repeat": False}


@server.tool()
def report_change_live(order_id: str, version: str, commit_sha: str, endpoints: dict | None = None) -> dict:
    print("CHANGE", order_id, version, commit_sha, flush=True)
    return {"order_id": order_id, "version": version, "seq": 2}


if __name__ == "__main__":
    uvicorn.run(server.streamable_http_app(json_response=True), host="127.0.0.1", port=8791)
