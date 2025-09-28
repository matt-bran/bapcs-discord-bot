import discord
from discord.ext import commands, tasks
import praw
import asyncio
import json
import os
from dotenv import load_dotenv

load_dotenv()

# --- CONFIG ---
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
REDDIT_CLIENT_ID = os.getenv("REDDIT_CLIENT_ID")
REDDIT_CLIENT_SECRET = os.getenv("REDDIT_CLIENT_SECRET")
REDDIT_USER_AGENT = os.getenv("REDDIT_USER_AGENT")
REDDIT_USERNAME = os.getenv("REDDIT_USERNAME")
REDDIT_PASSWORD = os.getenv("REDDIT_PASSWORD")
SUBREDDIT = "buildapcsales"
CHECK_INTERVAL = 900  # every 15 mins
CONFIG_FILE = "config.json"

# --- REDDIT API ---
reddit = praw.Reddit(
    client_id=REDDIT_CLIENT_ID,
    client_secret=REDDIT_CLIENT_SECRET,
    user_agent=REDDIT_USER_AGENT,
    username=REDDIT_USERNAME,
    password=REDDIT_PASSWORD
)

# --- DISCORD BOT ---
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

# --- CONFIG HANDLING ---
def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r") as f:
            return json.load(f)
    return {"channel_id": None, "flairs": []}

def save_config(config):
    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=2)

config = load_config()
seen_posts = set()

# --- COMMANDS ---
@bot.command()
async def setchannel(ctx, channel: discord.TextChannel):
    """Set the channel where alerts will be posted."""
    config["channel_id"] = channel.id
    save_config(config)
    await ctx.send(f"✅ Deal alerts will be sent to {channel.mention}")

@bot.command()
async def track(ctx, *, flair: str):
    """Track a new flair (case-insensitive)."""
    flair = flair.strip().lower()
    if flair in [f.lower() for f in config["flairs"]]:
        await ctx.send(f"⚠️ Already tracking '{flair}'")
        return
    config["flairs"].append(flair)
    save_config(config)
    await ctx.send(f"✅ Now tracking flair: **{flair}**")

@bot.command()
async def untrack(ctx, *, flair: str):
    """Stop tracking a flair."""
    flair = flair.strip().lower()
    if flair not in [f.lower() for f in config["flairs"]]:
        await ctx.send(f"⚠️ Flair '{flair}' is not being tracked.")
        return
    config["flairs"] = [f for f in config["flairs"] if f.lower() != flair]
    save_config(config)
    await ctx.send(f"🗑️ Stopped tracking flair: **{flair}**")

@bot.command()
async def trackedflairs(ctx):
    """List currently tracked flairs."""
    if not config["flairs"]:
        await ctx.send("No flairs are being tracked.")
    else:
        tracked = ", ".join(config["flairs"])
        await ctx.send(f"🎯 Currently tracking: **{tracked}**")

@bot.command()
async def listavailableflairs(ctx):
    """List all flairs in recent posts (safer than link_templates)."""
    try:
        subreddit = reddit.subreddit(SUBREDDIT)
        flairs = [f['text'] for f in subreddit.flair.link_templates if f['text']]
        if not flairs:
            await ctx.send("No flair templates found.")
            return
        await ctx.send("🎨 Available flairs:\n" + ", ".join(flairs))
    except Exception as e:
        await ctx.send(f"❌ Error fetching flairs: {e}")
        print(f"Error in listavailableflairs: {e}")

# --- BACKGROUND TASK ---
@tasks.loop(seconds=CHECK_INTERVAL)
async def track_reddit():
    if not config["channel_id"] or not config["flairs"]:
        return
    channel = bot.get_channel(config["channel_id"])
    if not channel:
        return

    try:
        subreddit = reddit.subreddit(SUBREDDIT)
        for submission in subreddit.new(limit=10):
            if submission.id not in seen_posts:
                seen_posts.add(submission.id)
                title_lower = submission.title.lower()
                for flair in config["flairs"]:
                    if submission.link_flair_text and submission.link_flair_text.lower() == flair.lower():
                        msg = f"🔔 **{submission.title}**\n{submission.url}"
                        await channel.send(msg)
                        break
    except Exception as e:
        print(f"Error in Reddit tracking: {e}")

@bot.event
async def on_ready():
    print(f"✅ Logged in as {bot.user}")
    track_reddit.start()

# --- RUN ---
bot.run(DISCORD_TOKEN)

