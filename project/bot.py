"""
STI2D Generator — Discord Admin Bot
Commands (admin-only):
  !genkey           — Generate a new random access key and append it to keys.txt
  !listkeys         — List all current valid keys (sent as a DM)
  !delkey <key>     — Remove a key from keys.txt
"""

import os
import random
import string
import pathlib

import discord
from discord.ext import commands

# ── Config ───────────────────────────────────────────────────────
# Set these in your environment or replace the defaults below.
BOT_TOKEN  = os.environ.get("DISCORD_BOT_TOKEN", "")
ADMIN_ID   = int(os.environ.get("DISCORD_ADMIN_ID", "0"))   # Your Discord user ID (integer)
KEYS_FILE  = pathlib.Path(__file__).parent / "keys.txt"
PREFIX     = "!"

# ── Key helpers ──────────────────────────────────────────────────

def generate_key(length: int = 12) -> str:
    """Generate a unique-looking random key (uppercase alphanumeric)."""
    chars = string.ascii_uppercase + string.digits
    while True:
        key = "".join(random.choices(chars, k=length))
        if key not in load_keys():
            return key


def load_keys() -> set[str]:
    try:
        return {
            line.strip()
            for line in KEYS_FILE.read_text().splitlines()
            if line.strip() and not line.strip().startswith("#")
        }
    except FileNotFoundError:
        return set()


def append_key(key: str) -> None:
    with open(KEYS_FILE, "a") as f:
        f.write(key + "\n")


def remove_key(key: str) -> bool:
    keys = load_keys()
    if key not in keys:
        return False
    keys.discard(key)
    KEYS_FILE.write_text("\n".join(sorted(keys)) + "\n")
    return True


# ── Bot setup ────────────────────────────────────────────────────

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix=PREFIX, intents=intents)


def is_admin(ctx: commands.Context) -> bool:
    return ctx.author.id == ADMIN_ID


# ── Events ───────────────────────────────────────────────────────

@bot.event
async def on_ready():
    print(f"[STI2D Bot] Logged in as {bot.user} (ID: {bot.user.id})")
    print(f"[STI2D Bot] Admin user ID: {ADMIN_ID}")
    print(f"[STI2D Bot] Keys file: {KEYS_FILE}")
    print("[STI2D Bot] Ready. Use !genkey, !listkeys, or !delkey.")


@bot.event
async def on_command_error(ctx: commands.Context, error: Exception):
    if isinstance(error, commands.CommandNotFound):
        return
    if isinstance(error, commands.CheckFailure):
        await ctx.message.add_reaction("🚫")
        return
    await ctx.send(f"❌ Error: {error}")


# ── Commands ─────────────────────────────────────────────────────

@bot.command(name="genkey", help="Generate a new access key and save it to keys.txt")
async def genkey(ctx: commands.Context):
    if not is_admin(ctx):
        await ctx.message.add_reaction("🚫")
        return

    key = generate_key()
    append_key(key)

    embed = discord.Embed(
        title="✅ New Access Key Generated",
        color=0x6366f1,
    )
    embed.add_field(name="Key", value=f"```{key}```", inline=False)
    embed.add_field(
        name="Total keys",
        value=str(len(load_keys())),
        inline=True,
    )
    embed.set_footer(text="STI2D Generator • keys.txt updated")

    # Reply in the channel + send a DM copy
    await ctx.reply(embed=embed, mention_author=False)
    try:
        await ctx.author.send(f"🔑 Your new key: `{key}`")
    except discord.Forbidden:
        pass  # DMs disabled — channel reply is enough


@bot.command(name="listkeys", help="List all valid keys (sent as a DM for privacy)")
async def listkeys(ctx: commands.Context):
    if not is_admin(ctx):
        await ctx.message.add_reaction("🚫")
        return

    keys = sorted(load_keys())
    if not keys:
        await ctx.reply("📭 No keys found in keys.txt.", mention_author=False)
        return

    key_list = "\n".join(keys)
    embed = discord.Embed(
        title=f"🔑 {len(keys)} Valid Access Key(s)",
        description=f"```\n{key_list}\n```",
        color=0x6366f1,
    )
    embed.set_footer(text="Sent privately — STI2D Generator")

    try:
        await ctx.author.send(embed=embed)
        await ctx.message.add_reaction("📬")
    except discord.Forbidden:
        # Can't DM — reply in channel (only do this if in a private/admin channel)
        await ctx.reply(embed=embed, mention_author=False)


@bot.command(name="delkey", help="Remove a key from keys.txt: !delkey <KEY>")
async def delkey(ctx: commands.Context, key: str = ""):
    if not is_admin(ctx):
        await ctx.message.add_reaction("🚫")
        return

    if not key:
        await ctx.reply("Usage: `!delkey <KEY>`", mention_author=False)
        return

    key = key.strip().upper()
    if remove_key(key):
        await ctx.reply(f"🗑️ Key `{key}` removed. {len(load_keys())} key(s) remaining.", mention_author=False)
    else:
        await ctx.reply(f"⚠️ Key `{key}` not found in keys.txt.", mention_author=False)


# ── Entry point ──────────────────────────────────────────────────

if __name__ == "__main__":
    if not BOT_TOKEN:
        print("[ERROR] DISCORD_BOT_TOKEN is not set.")
        print("  Set it with: export DISCORD_BOT_TOKEN=your_token_here")
        raise SystemExit(1)
    if ADMIN_ID == 0:
        print("[WARN] DISCORD_ADMIN_ID is not set — all !genkey calls will be refused.")
        print("  Set it with: export DISCORD_ADMIN_ID=your_discord_user_id")

    bot.run(BOT_TOKEN)
