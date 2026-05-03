import os
import disnake
from disnake.ext import commands
from dotenv import load_dotenv

load_dotenv()

intents = disnake.Intents.all()
bot = commands.Bot(
    command_prefix="!",
    intents=intents,
    help_command=None
)

# Message delete timing settings (in seconds)
MESSAGE_DELETE_TIMING = {
    "info_commands": 30,      # Information commands
    "level_commands": 45,     # Level commands
    "backup_commands": 120,   # Backup commands (longer - important info)
    "error_messages": 15      # Error messages
}

@bot.event
async def on_ready():
    print(f"Bot {bot.user} is ready!")
    print(f"Connected to {len(bot.guilds)} servers")
    activity = disnake.Activity(type=disnake.ActivityType.watching, name="server statistics")
    await bot.change_presence(activity=activity)

@bot.event
async def on_guild_join(guild):
    print(f"Bot added to server: {guild.name} (ID: {guild.id})")

@bot.event
async def on_guild_remove(guild):
    print(f"Bot removed from server: {guild.name} (ID: {guild.id})")

# Load cogs
cogs_to_load = ["cogs.backup", "cogs.levels", "cogs.stats", "cogs.general"]
for cog in cogs_to_load:
    try:
        bot.load_extension(cog)
        print(f"Loaded cog {cog}")
    except Exception as e:
        print(f"Error loading cog {cog}: {e}")

if __name__ == "__main__":
    token = os.getenv("DISCORD_BOT_TOKEN")
    if not token:
        print("Error: Bot token not found in .env file")
    else:
        bot.run(token)