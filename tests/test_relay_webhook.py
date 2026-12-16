from harness.relay import find_envelope


def test_envelope_found_anywhere():
    env = {"type": "approval.decided", "timestamp": "t", "data": {"approval_id": "ap_1", "decision": "approved"}}
    assert find_envelope({"kind": "webhook", "delivery": {"body": env}})["type"] == "approval.decided"
    import json
    assert find_envelope({"kind": "webhook", "args": {"payload": json.dumps(env)}})["data"]["approval_id"] == "ap_1"
    assert find_envelope({"kind": "webhook", "x": [{"event": "refund.settled"}]})["type"] == "refund.settled"
    assert find_envelope({"kind": "call", "tool": "deliver", "args": {"kind": "ticket.created"}}) == {}
