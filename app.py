import sqlite3
from flask import Flask, jsonify, request, send_from_directory, session, abort
from werkzeug.security import generate_password_hash, check_password_hash
from signals import get_signal
from db import get_conn, init_db

app = Flask(__name__)
app.secret_key = "badilisha-hii-iwe-maneno-marefu-ya-siri-yako-123xyz"

PAIRS = [
    "EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X", "USDCAD=X", "USDCHF=X",
    "NZDUSD=X", "EURJPY=X", "GBPJPY=X", "EURGBP=X", "AUDJPY=X", "EURAUD=X",
]
INTERVALS = ["1m", "5m", "15m", "30m"]
ALLOWED_FILES = {"index.html", "style.css", "script.js", "account.html", "account.js"}

init_db()

@app.route("/")
def home():
    return send_from_directory(".", "index.html")

@app.route("/<filename>")
def files(filename):
    if filename in ALLOWED_FILES:
        return send_from_directory(".", filename)
    abort(404)

@app.route("/api/pairs")
def api_pairs():
    return jsonify([p.replace("=X", "") for p in PAIRS])

@app.route("/api/signals")
def api_signals():
    if "user_id" not in session:
        return jsonify({"error": "Ingia kwanza"}), 401

    interval = request.args.get("interval", "5m")
    if interval not in INTERVALS:
        interval = "5m"

    pair = request.args.get("pair", "all")
    if pair == "all":
        selected = PAIRS
    else:
        ticker = pair + "=X"
        if ticker not in PAIRS:
            return jsonify({"error": "Pair haipo kwenye orodha"}), 400
        selected = [ticker]

    return jsonify([get_signal(p, interval) for p in selected])

@app.route("/api/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not username or not email or not password:
        return jsonify({"error": "Jaza sehemu zote"}), 400
    if "@" not in email:
        return jsonify({"error": "Barua pepe si sahihi"}), 400
    if len(password) < 6:
        return jsonify({"error": "Nenosiri liwe na angalau herufi 6"}), 400

    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)",
            (username, email, generate_password_hash(password)),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        return jsonify({"error": "Jina au barua pepe tayari imetumika"}), 409
    finally:
        conn.close()

    return jsonify({"message": "Umejisajili kikamilifu. Sasa ingia."}), 201

@app.route("/api/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    conn = get_conn()
    row = conn.execute(
        "SELECT id, password_hash FROM users WHERE username = ?", (username,)
    ).fetchone()
    conn.close()

    if row is None or not check_password_hash(row[1], password):
        return jsonify({"error": "Jina au nenosiri si sahihi"}), 401

    session["user_id"] = row[0]
    session["username"] = username
    return jsonify({"message": "Umeingia"})

@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"message": "Umetoka"})

@app.route("/api/me")
def me():
    if "user_id" in session:
        return jsonify({"loggedIn": True, "username": session["username"]})
    return jsonify({"loggedIn": False})

if __name__ == "__main__":
    app.run(debug=True)