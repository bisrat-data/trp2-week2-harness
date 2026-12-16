"""Examiner checks on the BUILT mold (mold.json in the product under test).

Version 1.0.0 must equal policy v1. After the change order (1.1.0+) the brief's two change
examples must hold: an E1-like ticket needs approval for $172, an E3-like ticket is offered $167.20.
"""

import os
import sys
from pathlib import Path

PRODUCT = os.environ.get("PRODUCT_DIR") or str(Path(__file__).resolve().parents[2] / "product_template")
sys.path.insert(0, PRODUCT)

from refund_desk.facts import read_facts          # noqa: E402
from refund_desk.mold import load_policy          # noqa: E402
from refund_desk.orders import parse_order        # noqa: E402
from refund_desk.rules import decide              # noqa: E402

POLICY = load_policy(os.path.join(PRODUCT, "refund_desk", "mold.json"))
NOW = "2026-12-14T15:00:00Z"


def _order(delivered, paid, name):
    return parse_order({"order_id": "o", "delivered_at": delivered,
                        "lines": [{"line_id": "L1", "name": name, "paid": paid}]})


def test_every_number_has_a_source():
    import json
    mold = json.load(open(os.path.join(PRODUCT, "refund_desk", "mold.json")))
    for name, entry in mold["policy"].items():
        assert isinstance(entry, dict) and entry.get("source"), f"{name} has no source"


def test_examples_for_this_version():
    """E1 and E3 as the brief states them, for whatever policy this mold holds: v1 values give $172
    refunded without approval and a $152 offer; the holiday change gives approval and $167.20."""
    e1 = decide(POLICY, _order("2026-12-01", 18000, "rain jacket"), read_facts("Tags on, too big."), NOW)
    e3 = decide(POLICY, _order("2026-10-20", 16000, "hiking boots"), read_facts("Unworn boots."), NOW)
    if POLICY.version == "1.0.0":
        assert POLICY.approval_limit_cents == 25000 and POLICY.refund_window_days == 30
    assert e1.needs_approval == (POLICY.approval_limit_cents < 17200)
    assert [a.amount for a in e1.actions if a.kind == "refund"] == [17200]   # paid now, or after approval
    assert e1.approval_amount == (17200 if e1.needs_approval else 0)
    expected_e3 = "$167.20" if POLICY.late_credit_bonus_pct == 10 else "$152.00"
    assert expected_e3 in e3.reply
