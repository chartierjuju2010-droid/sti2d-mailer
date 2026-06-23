"""
STI2D Generator — Unified entry point for Render deployment.
Runs the Flask web app and the Discord admin bot simultaneously:
  - Flask runs in a background daemon thread
  - A keep-alive thread pings /ping every 14 minutes (prevents Render free-tier sleep)
  - The Discord bot runs in the main thread (blocks, as discord.py requires)

Required env vars:
  PORT                — HTTP port (Render sets this automatically)
  SESSION_SECRET      — Flask session signing key
  DISCORD_BOT_TOKEN   — Discord bot token
  DISCORD_ADMIN_ID    — Your Discord user ID (integer)
  RENDER_EXTERNAL_URL — Full public URL of this Render service
                        (e.g. https://my-app.onrender.com)
                        Set this manually in Render → Environment after first deploy.
"""

import os
import time
import threading

import requests as req_lib

# ── Flask app ────────────────────────────────────────────────────
from app import app

# ── Discord bot ──────────────────────────────────────────────────
from bot import bot, BOT_TOKEN, ADMIN_ID


# ── Flask thread ─────────────────────────────────────────────────

def run_flask() -> None:
    port = int(os.environ.get("PORT", 5000))
    print(f"[Flask] Starting on port {port}")
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)


# ── Keep-alive thread ────────────────────────────────────────────

def keep_alive() -> None:
    """
    Ping the /ping endpoint every 14 minutes so Render's free tier
    doesn't spin down the server after 15 minutes of inactivity.
    Set RENDER_EXTERNAL_URL to your Render public URL to enable this.
    """
    base_url = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
    if not base_url:
        print("[Keep-Alive] RENDER_EXTERNAL_URL not set — auto-ping disabled.")
        return

    ping_url = f"{base_url}/ping"
    print(f"[Keep-Alive] Will ping {ping_url} every 14 minutes.")

    while True:
        time.sleep(14 * 60)
        try:
            r = req_lib.get(ping_url, timeout=10)
            print(f"[Keep-Alive] Ping → {r.status_code}")
        except Exception as exc:
            print(f"[Keep-Alive] Ping failed: {exc}")


# ── Entry point ──────────────────────────────────────────────────

if __name__ == "__main__":
    # Validate required secrets
    if not BOT_TOKEN:
        print("[ERROR] DISCORD_BOT_TOKEN is not set. Bot will not start.")
        raise SystemExit(1)
    if ADMIN_ID == 0:
        print("[WARN] DISCORD_ADMIN_ID is not set — all bot commands will be refused.")

    # Start Flask in a daemon thread
    flask_thread = threading.Thread(target=run_flask, daemon=True, name="flask")
    flask_thread.start()

    # Start keep-alive pinger in a daemon thread
    ka_thread = threading.Thread(target=keep_alive, daemon=True, name="keep-alive")
    ka_thread.start()

    # Run the Discord bot in the main thread (bot.run() blocks until stopped)
    print("[Discord] Starting bot...")
    bot.run(BOT_TOKEN)
