from harness.relay import find_envelope


def test_envelope_found_anywhere():
    env = {"type": "approval.decided", "timestamp": "t", "data": {"approval_id": "ap_1", "decision": "approved"}}
    assert find_envelope({"kind": "webhook", "delivery": {"body": env}})["type"] == "approval.decided"
    import json
    assert find_envelope({"kind": "webhook", "args": {"payload": json.dumps(env)}})["data"]["approval_id"] == "ap_1"
    assert find_envelope({"kind": "webhook", "x": [{"event": "refund.settled"}]})["type"] == "refund.settled"
    assert find_envelope({"kind": "call", "tool": "deliver", "args": {"kind": "ticket.created"}}) == {}


def test_real_run3_letter_shape_gives_the_body_data():
    letter = {"message_id": "m", "kind": "webhook", "type": "approval.decided", "target": "webhook_url",
              "webhook_id": "w1", "body": {"data": {"approval_id": "ap_1", "decision": "approved"},
                                           "type": "approval.decided", "timestamp": "t"}}
    env = find_envelope(letter)
    assert env["data"]["approval_id"] == "ap_1"
