import discord
from discord.ext import commands, tasks
import praw
import asyncio
import json
import os
import logging
from dotenv import load_dotenv

load_dotenv()

# --- LOGGING ---
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger("buildapcsales-bot")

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
            data = json.load(f)
            if "seen_posts" not in data:
                data["seen_posts"] = []
            return data
    return {"channel_id": None, "flairs": [], "seen_posts": []}

def save_config(config):
    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=2)

config = load_config()
seen_posts = set(config.get("seen_posts", []))

def get_available_flairs():
    try:
        subreddit = reddit.subreddit(SUBREDDIT)
        return [f['text'] for f in subreddit.flair.link_templates if f.get('text')]
    except Exception:
        logger.exception("Error fetching available flairs")
        return []

# --- COMMANDS ---
@bot.command()
async def setchannel(ctx, channel: discord.TextChannel):
    config["channel_id"] = channel.id
    save_config(config)
    logger.info(f"Channel set to {channel} ({channel.id}) by {ctx.author}")
    await ctx.send(f"✅ Deal alerts will be sent to {channel.mention}")

@bot.command()
async def track(ctx, *, flair: str):
    flair_input = flair.strip()
    available_flairs = get_available_flairs()
    match = next((f for f in available_flairs if f.lower() == flair_input.lower()), None)


    if not match:
        await ctx.send(f"❌ '{flair_input}' is not a valid flair. Use !listflairs to see available options.")
        logger.warning(f"User {ctx.author} tried to track invalid flair '{flair_input}'")
        return


    if match.lower() in [f.lower() for f in config["flairs"]]:
        await ctx.send(f"⚠️ Already tracking '{match}'")
        return


    config["flairs"].append(match)
    save_config(config)
    logger.info(f"Tracking new flair '{match}' added by {ctx.author}")
    await ctx.send(f"✅ Now tracking flair: **{match}**")

@bot.command()
async def untrack(ctx, *, flair: str):
    flair = flair.strip().lower()
    if flair not in [f.lower() for f in config["flairs"]]:
        await ctx.send(f"⚠️ Flair '{flair}' is not being tracked.")
        return
    config["flairs"] = [f for f in config["flairs"] if f.lower() != flair]
    save_config(config)
    logger.info(f"Stopped tracking flair '{flair}' by {ctx.author}")
    await ctx.send(f"🗑️ Stopped tracking flair: **{flair}**")

@bot.command()
async def trackedflairs(ctx):
    if not config["flairs"]:
        await ctx.send("No flairs are being tracked.")
    else:
        tracked = ", ".join(config["flairs"])
        logger.debug(f"Tracked flairs requested by {ctx.author}: {tracked}")
        await ctx.send(f"🎯 Currently tracking: **{tracked}**")

@bot.command()
async def listflairs(ctx):
    try:
        subreddit = reddit.subreddit(SUBREDDIT)
        flairs = [f['text'] for f in subreddit.flair.link_templates if f.get('text')]
        if not flairs:
            await ctx.send("No flair templates found.")
            return

        embed = discord.Embed(
            title=f"Categories in r/{SUBREDDIT}",
            description="\n".join(flairs),
            color=discord.Color.blue()
        )
        embed.set_footer(text="Fetched via Reddit API")
        logger.debug(f"Available flairs fetched: {flairs}")
        await ctx.send(embed=embed)
    except Exception:
        await ctx.send("❌ Error fetching flairs.")
        logger.exception("Error in listflairs")

@tasks.loop(seconds=CHECK_INTERVAL)
async def track_reddit():
    if not config["channel_id"] or not config["flairs"]:
        logger.debug("Skipping track_reddit: channel_id or flairs not set")
        return

    channel = bot.get_channel(config["channel_id"])
    if not channel:
        logger.warning(f"Channel ID {config['channel_id']} not found")
        return

    try:
        subreddit = reddit.subreddit(SUBREDDIT)
        for submission in subreddit.new(limit=30):
            logger.debug(f"Checking submission {submission.id}: {submission.title}")
            if submission.id not in seen_posts:
                logger.info(f"New post detected: {submission.id} | {submission.title}")
                seen_posts.add(submission.id)

                if len(seen_posts) > 100:
                    seen_posts_list = list(seen_posts)[-100:]
                    seen_posts.clear()
                    seen_posts.update(seen_posts_list)

                config["seen_posts"] = list(seen_posts)
                save_config(config)

                for flair in config["flairs"]:
                    logger.debug(f"Comparing flair '{submission.link_flair_text}' with tracked '{flair}'")
                    if submission.link_flair_text and submission.link_flair_text.lower() == flair.lower():
                        msg = f"🔔 **{submission.title}**\nhttps://reddit.com{submission.permalink}"
                        logger.info(f"Posting deal for submission {submission.id} to channel {channel}")
                        await channel.send(msg)
                        break
            else:
                logger.debug(f"Skipping already seen post: {submission.id}")
    except Exception:
        logger.exception("Error in Reddit tracking")

@bot.event
async def on_ready():
    logger.info(f"✅ Logged in as {bot.user}")
    track_reddit.start()

# --- RUN ---
bot.run(DISCORD_TOKEN)
