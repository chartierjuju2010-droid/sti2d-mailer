import os
import random
import string

import requests
from flask import Flask, jsonify, redirect, render_template, request, session, url_for

app = Flask(__name__)
app.secret_key = os.environ.get("SESSION_SECRET", "sti2d-dev-secret")

KEYS_FILE = os.path.join(os.path.dirname(__file__), "keys.txt")
BASE_URL  = "https://api.mail.tm"


def load_keys() -> set[str]:
    """Read valid access keys from keys.txt (one per line). Strips blanks and comments."""
    try:
        with open(KEYS_FILE, "r") as f:
            return {
                line.strip()
                for line in f
                if line.strip() and not line.strip().startswith("#")
            }
    except FileNotFoundError:
        return {"STI2D2024"}  # safe fallback if file is missing


# ── mail.tm helpers ──────────────────────────────────────────────

def rnd(n: int = 10) -> str:
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=n))


def get_domains() -> list[str]:
    r = requests.get(f"{BASE_URL}/domains", timeout=10)
    r.raise_for_status()
    items = r.json().get("hydra:member", [])
    if not items:
        raise RuntimeError("No domains available from mail.tm")
    return [d["domain"] for d in items]


def create_account(address: str, password: str) -> dict:
    r = requests.post(
        f"{BASE_URL}/accounts",
        json={"address": address, "password": password},
        timeout=10,
    )
    if r.status_code == 422:
        raise RuntimeError(f"Account creation failed: {r.text}")
    r.raise_for_status()
    return r.json()


def get_token(address: str, password: str) -> str:
    r = requests.post(
        f"{BASE_URL}/token",
        json={"address": address, "password": password},
        timeout=10,
    )
    r.raise_for_status()
    return r.json()["token"]


def fetch_messages(token: str) -> list[dict]:
    r = requests.get(
        f"{BASE_URL}/messages",
        headers={"Authorization": f"Bearer {token}"},
        timeout=10,
    )
    r.raise_for_status()
    return r.json().get("hydra:member", [])


def fetch_detail(token: str, msg_id: str) -> dict:
    r = requests.get(
        f"{BASE_URL}/messages/{msg_id}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=10,
    )
    r.raise_for_status()
    return r.json()


def delete_account(token: str, account_id: str) -> None:
    try:
        requests.delete(
            f"{BASE_URL}/accounts/{account_id}",
            headers={"Authorization": f"Bearer {token}"},
            timeout=10,
        )
    except Exception:
        pass


def _clear_mailbox():
    if session.get("token") and session.get("account_id"):
        delete_account(session["token"], session["account_id"])
    session.pop("email", None)
    session.pop("token", None)
    session.pop("account_id", None)


# ── Auth guard ───────────────────────────────────────────────────

def require_auth():
    if not session.get("authenticated"):
        return redirect(url_for("login"))
    return None


# ── Routes ───────────────────────────────────────────────────────

@app.route("/")
def index():
    if session.get("authenticated"):
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("authenticated"):
        return redirect(url_for("dashboard"))
    error = None
    if request.method == "POST":
        key = request.form.get("access_key", "").strip()
        if key in load_keys():
            session["authenticated"] = True
            return redirect(url_for("dashboard"))
        error = "Invalid access key. Please try again."
    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    _clear_mailbox()
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
def dashboard():
    guard = require_auth()
    if guard:
        return guard
    return render_template(
        "dashboard.html",
        email=session.get("email"),
        active=bool(session.get("token")),
    )


# ── JSON API ─────────────────────────────────────────────────────

@app.route("/api/generate", methods=["POST"])
def api_generate():
    if not session.get("authenticated"):
        return jsonify({"error": "Unauthorized"}), 401
    _clear_mailbox()
    try:
        password = rnd(16)
        domains  = get_domains()
        address  = f"{rnd(10)}@{domains[0]}"
        account  = create_account(address, password)
        token    = get_token(address, password)
        session["email"]      = address
        session["token"]      = token
        session["account_id"] = account["id"]
        return jsonify({"success": True, "email": address})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/messages")
def api_messages():
    if not session.get("authenticated"):
        return jsonify({"error": "Unauthorized"}), 401
    if not session.get("token"):
        return jsonify({"messages": [], "email": None, "active": False})
    try:
        raw      = fetch_messages(session["token"])
        messages = []
        for msg in raw:
            try:
                d = fetch_detail(session["token"], msg["id"])
                messages.append({
                    "id":      d.get("id", ""),
                    "from":    d.get("from", {}).get("address", "unknown"),
                    "subject": d.get("subject", "(no subject)"),
                    "date":    d.get("createdAt", ""),
                    "text":    (d.get("text", "") or "").strip(),
                    "hasHtml": bool(d.get("html")),
                })
            except Exception:
                pass
        return jsonify({
            "messages": messages,
            "email":    session.get("email"),
            "active":   True,
        })
    except Exception as exc:
        return jsonify({"error": str(exc), "messages": [], "active": False}), 500


@app.route("/api/stop", methods=["POST"])
def api_stop():
    if not session.get("authenticated"):
        return jsonify({"error": "Unauthorized"}), 401
    _clear_mailbox()
    return jsonify({"success": True})


@app.route("/ping")
def ping():
    return "pong", 200


# ── Run ──────────────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
