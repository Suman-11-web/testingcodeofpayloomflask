import hashlib
import hmac
import os
import re
import sqlite3
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4

from flask import Flask, abort, g, redirect, render_template, request, url_for

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 256 * 1024
MODE = os.environ.get("PAYLOOM_MODE", "live").strip()
API_KEY = os.environ.get("PAYLOOM_PUBLIC_KEY", "").strip()
SIGNING_KEY = os.environ.get("PAYLOOM_SIGNING_KEY", "").strip()
if MODE not in {"test", "live"} or not API_KEY or not SIGNING_KEY:
    raise RuntimeError("Set PAYLOOM_PUBLIC_KEY and PAYLOOM_SIGNING_KEY for the selected PAYLOOM_MODE (live or test).")

PRODUCT = "Notebook"
PRICE_PAISE = 1000
DB_PATH = Path(__file__).with_name(f"orders-{MODE}.sqlite3")


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH, timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.executescript("""
            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY, amount_paise INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending', reference TEXT
            );
            CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY);
        """)
    return g.db


@app.teardown_appcontext
def close_db(error):
    if "db" in g:
        g.db.close()


def get_order(order_id):
    order = db().execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    return order or abort(404)


@app.after_request
def private_pages(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.get("/")
def shop():
    return render_template("shop.html", product=PRODUCT, price=f"{PRICE_PAISE / 100:.2f}",
                           order_id=uuid4().hex)


@app.post("/buy")
def buy():
    order_id = request.form.get("order_id", "")
    if not re.fullmatch(r"[a-f0-9]{32}", order_id):
        abort(400)
    connection = db()
    with connection:
        connection.execute("INSERT OR IGNORE INTO orders (id,amount_paise) VALUES (?,?)",
                           (order_id, PRICE_PAISE))
    return redirect(url_for("checkout", order_id=order_id), code=303)


@app.get("/checkout/<order_id>")
def checkout(order_id):
    order = get_order(order_id)
    if order["status"] != "pending":
        return redirect(url_for("result", order_id=order_id))
    return render_template("checkout.html", order=order, product=PRODUCT, api_key=API_KEY)


@app.get("/p/success")
@app.get("/p/failed", endpoint="failed")
def result():
    order_id = request.args.get("order_id")
    order = get_order(order_id) if order_id else None
    return render_template("result.html", order=order, cancelled=request.endpoint == "failed")


def money(value):
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        abort(422, "Invalid amount")
    if not number.is_finite():
        abort(422, "Invalid amount")
    return number


def full_amount_matches(data, order):
    expected = Decimal(order["amount_paise"]) / 100
    if "amount" not in data and "amount_paise" not in data:
        return False
    return (("amount" not in data or money(data["amount"]) == expected)
            and ("amount_paise" not in data or money(data["amount_paise"]) == order["amount_paise"])
            and data.get("currency", "INR") == "INR"
            and money(data.get("cod_balance_due", 0)) == 0)


@app.post("/api/payloom/webhook")
def webhook():
    raw = request.get_data()
    signature = request.headers.get("X-PayLoom-Signature", "").strip().encode()
    expected = hmac.new(SIGNING_KEY.encode(), raw, hashlib.sha256).hexdigest().encode()
    if not hmac.compare_digest(expected, signature):
        abort(401)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400)
    event = data.get("event")
    header_event = request.headers.get("X-PayLoom-Event")
    if header_event and event and event != header_event:
        abort(400)
    if (event or header_event) == "webhook.test_ping":
        return {"ok": True}
    if not isinstance(event, str):
        abort(400, "Missing event in signed body")
    if data.get("mode", request.headers.get("X-PayLoom-Mode")) != MODE:
        abort(422, "Wrong gateway mode")
    if data.get("api_key", API_KEY) != API_KEY:
        abort(422, "Wrong gateway key")
    states = {"payment.approved": "paid", "payment.confirmed": "paid",
              "payment.utr_submitted": "review", "payment.cod_confirmed": "cod",
              "payment.rejected": "rejected", "checkout.expired": "expired"}
    if MODE == "test" and data.get("mode") == "test":
        states["payment.test_approved"] = "paid"
    if event not in states:
        return {"ok": True, "ignored": True}
    event_id = data.get("event_id") or request.headers.get("X-PayLoom-Event-Id")
    order_id = data.get("order_id") or data.get("merchant_order_id")
    if not isinstance(event_id, str) or not event_id or not isinstance(order_id, str):
        abort(400)
    connection = db()
    with connection:
        # Deduplication and order update commit together, even on simultaneous retries.
        inserted = connection.execute("INSERT OR IGNORE INTO events VALUES (?)", (event_id,))
        if not inserted.rowcount:
            return {"ok": True, "duplicate": True}
        order = get_order(order_id)
        status = states[event]
        if status == "paid":
            if event == "payment.confirmed" and data.get("fulfilment_authorized") is not True:
                abort(422, "Provider has not authorized fulfilment")
            if data.get("method") in ("cod", "partial_cod") or not full_amount_matches(data, order):
                abort(422, "Expected full prepaid order amount")
        # Verified approval wins even if the browser cancelled or the QR expired.
        # An old pending/expiry delivery must not undo a later decision.
        allowed = {"paid": {"pending", "review", "expired", "rejected", "cod"},
                   "review": {"pending", "expired"}, "rejected": {"pending", "review", "expired"},
                   "expired": {"pending"}, "cod": {"pending"}}[status]
        if order["status"] in allowed:
            reference = data.get("reference_code")
            connection.execute("UPDATE orders SET status=?,reference=COALESCE(?,reference) WHERE id=?",
                               (status, reference if isinstance(reference, str) else None, order_id))
    return {"ok": True}


if __name__ == "__main__":
    app.run(port=5050)
