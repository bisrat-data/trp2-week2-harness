"""Sim Hours reuses order ids across runs (16 Dec: "check-order-1" in two contract checks).
The second run's order must be a NEW order, and order_status must show the newest one."""

import importlib
import os
import sys


def test_same_order_id_in_two_runs_is_two_orders(tmp_path, monkeypatch):
    monkeypatch.setenv("HARNESS_DB", str(tmp_path / "h.db"))
    sys.modules.pop("harness.store", None)
    store = importlib.import_module("harness.store")
    first, new1 = store.add_order_once({"order_id": "check-order-1", "run_id": "run-A"}, "prod-check-order-1-run-A")
    again, new2 = store.add_order_once({"order_id": "check-order-1", "run_id": "run-A"}, "prod-check-order-1-run-A")
    second, new3 = store.add_order_once({"order_id": "check-order-1", "run_id": "run-B"}, "prod-check-order-1-run-B")
    assert (new1, new2, new3) == (True, False, True)
    assert first["order_id"] != second["order_id"]
    store.update_order(second["order_id"], state="live")
    assert store.get_order("check-order-1")["run_id"] == "run-B"          # bare id -> newest run
    assert store.get_order("check-order-1")["state"] == "live"
    assert store.get_order_payload(first["order_id"])["run_id"] == "run-A"
    sys.modules.pop("harness.store", None)
    os.environ.pop("HARNESS_DB", None)
