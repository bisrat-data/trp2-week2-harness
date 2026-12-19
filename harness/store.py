"""The harness's filing cabinet: one SQLite file on disk.

Why a file and not memory? If the harness restarts in the middle of a shift, it must still
remember every order and every delivery it already answered (exactly-once).
SQLite is built into Python, so nothing extra to install.
"""

import json
import os
import sqlite3
import threading
import time

DB_PATH = os.environ.get("HARNESS_DB", os.path.join(os.environ.get("SIMHOURS_WORKDIR", "runs"), "harness.db"))

_lock = threading.Lock()  # one writer at a time: like one clerk at the filing cabinet


def _connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS orders (
            order_id   TEXT PRIMARY KEY,
            run_id     TEXT,
            kind       TEXT,
            product_id TEXT,
            payload    TEXT,      -- the whole submit_order input, as JSON (tokens included: never commit the DB)
            state      TEXT,      -- queued, discovering, building, testing, deploying, live, failed
            stage      TEXT,
            note       TEXT,
            release    TEXT,      -- JSON release record once built
            created_at REAL,
            updated_at REAL
        );
        CREATE TABLE IF NOT EXISTS deliveries (
            product_id   TEXT,
            request_id   TEXT,
            kind         TEXT,
            virtual_now  TEXT,
            result       TEXT,    -- the exact answer we gave, as JSON
            served_by    TEXT,    -- version that served it
            status       TEXT,
            received_at  REAL,
            answered_at  REAL,
            PRIMARY KEY (product_id, request_id)
        );
        """
    )
    return conn


_conn = _connect()


# ---------- orders ----------
# Sim Hours reuses order ids across runs ("check-order-1" in every contract check, 16 Dec), so an
# order is stored under the key "<order_id>@<run_id>". Lookups by the bare order_id (order_status
# carries no run_id) take the NEWEST order with that id.
def order_key(order_id: str, run_id: str | None) -> str:
    return f"{order_id}@{run_id}" if run_id else order_id


def resolve(order_id: str) -> str | None:
    row = _conn.execute("SELECT order_id FROM orders WHERE order_id=? OR order_id LIKE ? "
                        "ORDER BY created_at DESC LIMIT 1", (order_id, order_id.replace("%", "") + "@%")).fetchone()
    return row[0] if row else None


def get_order(order_id: str) -> dict | None:
    key = resolve(order_id)
    row = _conn.execute(
        "SELECT order_id, run_id, kind, product_id, state, stage, note, release FROM orders WHERE order_id=?",
        (key,),
    ).fetchone() if key else None
    if not row:
        return None
    keys = ["order_id", "run_id", "kind", "product_id", "state", "stage", "note", "release"]
    order = dict(zip(keys, row))
    order["release"] = json.loads(order["release"]) if order["release"] else None
    return order


def add_order_once(order: dict, product_id: str) -> tuple[dict, bool]:
    """Save a new order. Returns (order, is_new). The same order_id twice IN ONE RUN is one order;
    the same order_id in a new run is a new order. The returned "order_id" is the storage key."""
    key = order_key(order["order_id"], order.get("run_id"))
    with _lock:
        row = _conn.execute("SELECT 1 FROM orders WHERE order_id=?", (key,)).fetchone()
        if row:
            return get_order(key), False
        now = time.time()
        _conn.execute(
            "INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (key, order.get("run_id"), order.get("kind"), product_id, json.dumps(order),
             "queued", "", "accepted", None, now, now),
        )
        _conn.commit()
        return get_order(key), True


def update_order(order_id: str, **fields) -> None:
    if "release" in fields and fields["release"] is not None:
        fields["release"] = json.dumps(fields["release"])
    sets = ", ".join(f"{k}=?" for k in fields) + ", updated_at=?"
    with _lock:
        _conn.execute(f"UPDATE orders SET {sets} WHERE order_id=?",
                      (*fields.values(), time.time(), resolve(order_id) or order_id))
        _conn.commit()


def newest_orders(count: int) -> list[tuple]:
    """(storage key, kind, state, updated_at), newest first."""
    return _conn.execute("SELECT order_id, kind, state, updated_at FROM orders ORDER BY created_at DESC LIMIT ?",
                         (count,)).fetchall()


def get_order_payload(order_id: str) -> dict | None:
    row = _conn.execute("SELECT payload FROM orders WHERE order_id=?", (resolve(order_id),)).fetchone()
    return json.loads(row[0]) if row else None


# ---------- deliveries ----------
def get_delivery(product_id: str, request_id: str) -> dict | None:
    row = _conn.execute(
        "SELECT result FROM deliveries WHERE product_id=? AND request_id=?", (product_id, request_id)
    ).fetchone()
    return json.loads(row[0]) if row else None


def save_delivery(product_id: str, request_id: str, kind: str, virtual_now: str,
                  result: dict, received_at: float) -> None:
    with _lock:
        _conn.execute(
            "INSERT OR IGNORE INTO deliveries VALUES (?,?,?,?,?,?,?,?,?)",
            (product_id, request_id, kind, virtual_now, json.dumps(result),
             result.get("served_by_version"), result.get("status"), received_at, time.time()),
        )
        _conn.commit()


def order_for_product(product_id: str) -> str | None:
    """The newest order for this product whose world holds an app token (a change order may
    bring fresher tokens than the first order)."""
    rows = _conn.execute("SELECT order_id, payload FROM orders WHERE product_id=? ORDER BY created_at DESC",
                         (product_id,)).fetchall()
    for order_id, payload in rows:
        if ((json.loads(payload or "{}").get("world") or {}).get("app_token")):
            return order_id
    return rows[0][0] if rows else None


def webhook_secrets() -> list[str]:
    """Every world.webhook_secret we were given (HTTPS mode: outbound webhooks are signed with it)."""
    found = []
    for (payload,) in _conn.execute("SELECT payload FROM orders").fetchall():
        try:
            secret = (json.loads(payload or "{}").get("world") or {}).get("webhook_secret")
        except ValueError:
            continue
        if secret and secret not in found:
            found.append(secret)
    return found
