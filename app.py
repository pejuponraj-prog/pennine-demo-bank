"""Pennine Demo Bank - a practice banking app for QA training.

This is a fictional bank. Do not use real personal or card data.
Run:  python app.py   then open http://127.0.0.1:5000
"""
import os
import secrets
import sqlite3
from datetime import datetime
from functools import wraps

from flask import (Flask, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "bank.db")

app = Flask(__name__)
app.secret_key = "pennine-demo-bank-practice-key"


# ---------------------------------------------------------------- database
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(reset=False):
    if reset and os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    db = sqlite3.connect(DB_PATH)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            full_name TEXT NOT NULL,
            api_token TEXT
        );
        CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            account_number TEXT UNIQUE NOT NULL,
            account_type TEXT NOT NULL,
            balance_pence INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            description TEXT NOT NULL,
            amount_pence INTEGER NOT NULL,
            balance_after_pence INTEGER NOT NULL
        );
        """
    )
    if db.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 0:
        seed(db)
    db.commit()
    db.close()


def seed(db):
    def add_customer(username, password, name, accounts):
        cur = db.execute(
            "INSERT INTO customers (username, password, full_name) VALUES (?,?,?)",
            (username, password, name))
        cid = cur.lastrowid
        for number, acc_type, pence in accounts:
            cur = db.execute(
                "INSERT INTO accounts (customer_id, account_number, account_type,"
                " balance_pence) VALUES (?,?,?,?)", (cid, number, acc_type, pence))
            db.execute(
                "INSERT INTO transactions (account_id, created_at, description,"
                " amount_pence, balance_after_pence) VALUES (?,?,?,?,?)",
                (cur.lastrowid, "2026-11-01 09:00:00", "Opening balance", pence, pence))

    add_customer("john", "demo123", "John Smith",
                 [("10000001", "Current", 100000), ("10000002", "Savings", 500000)])
    add_customer("mary", "test123", "Mary Jones",
                 [("20000001", "Current", 25050)])


# ---------------------------------------------------------------- helpers
def money(pence):
    return f"£{pence / 100:,.2f}"


app.jinja_env.filters["money"] = money


def parse_amount(text):
    """Return amount in pence, or None if not a valid number."""
    try:
        value = round(float(text) * 100)
    except (TypeError, ValueError):
        return None
    return value


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "customer_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def current_customer():
    return get_db().execute("SELECT * FROM customers WHERE id=?",
                            (session["customer_id"],)).fetchone()


def customer_accounts(customer_id):
    return get_db().execute(
        "SELECT * FROM accounts WHERE customer_id=? ORDER BY id",
        (customer_id,)).fetchall()


def do_transfer(customer_id, from_id, to_id, pence, check_balance=True):
    """Move money between two of the customer's own accounts.
    Returns (ok, message)."""
    db = get_db()
    src = db.execute("SELECT * FROM accounts WHERE id=? AND customer_id=?",
                     (from_id, customer_id)).fetchone()
    dst = db.execute("SELECT * FROM accounts WHERE id=? AND customer_id=?",
                     (to_id, customer_id)).fetchone()
    if src is None or dst is None:
        return False, "Account not found"
    if pence is None:
        return False, "Please enter a valid amount"
    if pence < 0:
        return False, "Amount must be greater than zero"
    if check_balance and pence > src["balance_pence"]:
        return False, "Insufficient funds"

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    new_src = src["balance_pence"] - pence
    db.execute("UPDATE accounts SET balance_pence=? WHERE id=?", (new_src, src["id"]))
    db.execute(
        "INSERT INTO transactions (account_id, created_at, description, amount_pence,"
        " balance_after_pence) VALUES (?,?,?,?,?)",
        (src["id"], now, f"Transfer to {dst['account_number']}", -pence, new_src))
    dst_balance = db.execute("SELECT balance_pence FROM accounts WHERE id=?",
                             (dst["id"],)).fetchone()[0]
    new_dst = dst_balance + pence
    db.execute("UPDATE accounts SET balance_pence=? WHERE id=?", (new_dst, dst["id"]))
    db.execute(
        "INSERT INTO transactions (account_id, created_at, description, amount_pence,"
        " balance_after_pence) VALUES (?,?,?,?,?)",
        (dst["id"], now, f"Transfer from {src['account_number']}", pence, new_dst))
    db.commit()
    return True, f"Transfer of {money(pence)} completed"


# ---------------------------------------------------------------- web pages
@app.route("/")
def home():
    if "customer_id" in session:
        return redirect(url_for("accounts"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        user = get_db().execute(
            "SELECT * FROM customers WHERE username=? AND password=?",
            (request.form.get("username", ""), request.form.get("password", ""))
        ).fetchone()
        if user:
            session["customer_id"] = user["id"]
            return redirect(url_for("accounts"))
        error = "Invalid username or password"
    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out")
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        full_name = request.form.get("full_name", "").strip()
        if not username or not full_name:
            error = "All fields are required"
        elif len(password) < 6:
            error = "Password must be at least 6 characters"
        else:
            db = get_db()
            cur = db.execute(
                "INSERT INTO customers (username, password, full_name) VALUES (?,?,?)",
                (username, password, full_name))
            cid = cur.lastrowid
            number = str(30000000 + cid)
            cur = db.execute(
                "INSERT INTO accounts (customer_id, account_number, account_type,"
                " balance_pence) VALUES (?,?,?,?)", (cid, number, "Current", 10000))
            db.execute(
                "INSERT INTO transactions (account_id, created_at, description,"
                " amount_pence, balance_after_pence) VALUES (?,?,?,?,?)",
                (cur.lastrowid, datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                 "Welcome bonus", 10000, 10000))
            db.commit()
            flash("Registration successful. Please log in.")
            return redirect(url_for("login"))
    return render_template("register.html", error=error)


@app.route("/accounts")
@login_required
def accounts():
    accs = customer_accounts(session["customer_id"])
    total = sum(a["balance_pence"] for a in accs)
    return render_template("accounts.html", customer=current_customer(),
                           accounts=accs, total=total)


@app.route("/transfer", methods=["GET", "POST"])
@login_required
def transfer():
    accs = customer_accounts(session["customer_id"])
    error = success = None
    if request.method == "POST":
        ok, msg = do_transfer(session["customer_id"],
                              request.form.get("from_account"),
                              request.form.get("to_account"),
                              parse_amount(request.form.get("amount")))
        if ok:
            success = msg
            accs = customer_accounts(session["customer_id"])
        else:
            error = msg
    return render_template("transfer.html", customer=current_customer(),
                           accounts=accs, error=error, success=success)


@app.route("/history/<int:account_id>")
@login_required
def history(account_id):
    db = get_db()
    acc = db.execute("SELECT * FROM accounts WHERE id=? AND customer_id=?",
                     (account_id, session["customer_id"])).fetchone()
    if acc is None:
        return render_template("error.html", message="Account not found"), 404
    txns = db.execute("SELECT * FROM transactions WHERE account_id=? ORDER BY id",
                      (account_id,)).fetchall()
    return render_template("history.html", customer=current_customer(),
                           account=acc, transactions=txns)


# ---------------------------------------------------------------- REST API
def api_customer():
    token = request.headers.get("X-Token")
    if not token:
        return None
    return get_db().execute("SELECT * FROM customers WHERE api_token=?",
                            (token,)).fetchone()


def acc_json(a):
    return {"id": a["id"], "account_number": a["account_number"],
            "type": a["account_type"], "balance": a["balance_pence"] / 100}


@app.post("/api/login")
def api_login():
    data = request.get_json(silent=True) or {}
    db = get_db()
    user = db.execute("SELECT * FROM customers WHERE username=? AND password=?",
                      (data.get("username"), data.get("password"))).fetchone()
    if not user:
        return jsonify(error="Invalid username or password"), 401
    token = secrets.token_hex(16)
    db.execute("UPDATE customers SET api_token=? WHERE id=?", (token, user["id"]))
    db.commit()
    return jsonify(token=token, customer_id=user["id"], name=user["full_name"])


@app.get("/api/accounts")
def api_accounts():
    user = api_customer()
    if not user:
        return jsonify(error="Unauthorised"), 401
    return jsonify([acc_json(a) for a in customer_accounts(user["id"])])


@app.get("/api/accounts/<int:account_id>/transactions")
def api_transactions(account_id):
    user = api_customer()
    if not user:
        return jsonify(error="Unauthorised"), 401
    db = get_db()
    acc = db.execute("SELECT * FROM accounts WHERE id=? AND customer_id=?",
                     (account_id, user["id"])).fetchone()
    if acc is None:
        return jsonify(error="Account not found"), 404
    rows = db.execute("SELECT * FROM transactions WHERE account_id=? ORDER BY id",
                      (account_id,)).fetchall()
    return jsonify([{"id": r["id"], "date": r["created_at"],
                     "description": r["description"],
                     "amount": r["amount_pence"] / 100,
                     "balance_after": r["balance_after_pence"] / 100} for r in rows])


@app.post("/api/transfer")
def api_transfer():
    user = api_customer()
    if not user:
        return jsonify(error="Unauthorised"), 401
    data = request.get_json(silent=True) or {}
    ok, msg = do_transfer(user["id"], data.get("from_account_id"),
                          data.get("to_account_id"), parse_amount(data.get("amount")),
                          check_balance=False)
    if not ok:
        return jsonify(error=msg), 400
    return jsonify(message=msg)


@app.post("/api/reset")
def api_reset():
    """Test helper: put the database back to its starting data."""
    init_db(reset=True)
    return jsonify(message="Database reset")


if __name__ == "__main__":
    init_db()
    print("Pennine Demo Bank running at http://127.0.0.1:5000")
    app.run(debug=False)
