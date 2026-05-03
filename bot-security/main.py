import os
import disnake
from disnake.ext import commands, tasks
from dotenv import load_dotenv
from database import Database
from utils.monitoring import Monitoring
import threading
import asyncio
import traceback

load_dotenv()


class SecurityBot(commands.Bot):
    def __init__(self):
        intents = disnake.Intents.default()
        intents.members = True
        intents.message_content = True
        intents.guilds = True

        super().__init__(
            command_prefix="!",
            intents=intents,
            help_command=None
        )

        self.db = Database("data/bot_data.db")
        self.monitoring = Monitoring(self)
        self.start_time = None
        self.performance_stats = {}

    async def on_ready(self):
        print(f'✅ Bot {self.user} successfully launched!')
        print(f'🆔 Bot ID: {self.user.id}')
        print(f'🖥️ Server count: {len(self.guilds)}')
        print(f'📡 Latency: {round(self.latency * 1000, 2)}ms')

        self.start_time = disnake.utils.utcnow()

        await self.db.init_db()

        self.monitoring.start_monitoring()

        self.cleanup_loop.start()
        self.stats_cleanup_loop.start()
        self.update_stats.start()

        self.performance_stats[0] = {
            "latency": self.latency * 1000,
            "guilds": len(self.guilds),
            "last_update": disnake.utils.utcnow()
        }

        await self.change_presence(
            activity=disnake.Activity(
                type=disnake.ActivityType.watching,
                name="server security 🔒"
            )
        )

        print("🚀 Bot fully ready to work!")

    @tasks.loop(minutes=30)
    async def cleanup_loop(self):
        """Background task for cleaning expired temporary roles"""
        try:
            expired_roles = await self.db.get_expired_temporary_roles()

            for role_entry in expired_roles:
                entry_id, guild_id, user_id, role_id = role_entry
                guild = self.get_guild(guild_id)
                if guild:
                    member = guild.get_member(user_id)
                    role = guild.get_role(role_id)

                    if member and role:
                        await member.remove_roles(role, reason="Temporary role expired")

                        settings = await self.db.get_guild_settings(guild_id)
                        if settings and settings[0]:
                            log_channel = guild.get_channel(settings[0])
                            if log_channel:
                                embed = disnake.Embed(
                                    title="Temporary Role Removed",
                                    description=f"Role {role.mention} was automatically removed from {member.mention}",
                                    color=disnake.Color.green()
                                )
                                await log_channel.send(embed=embed)

                await self.db.remove_temporary_role(entry_id)

        except Exception as e:
            print(f"❌ Error in cleanup_loop: {e}")

    @tasks.loop(hours=24)
    async def stats_cleanup_loop(self):
        """Cleanup old statistics (older than 30 days)"""
        try:
            pass
        except Exception as e:
            print(f"❌ Statistics cleanup error: {e}")

    @tasks.loop(minutes=5)
    async def update_stats(self):
        """Update bot statistics"""
        self.performance_stats[0] = {
            "latency": self.latency * 1000,
            "guilds": len(self.guilds),
            "last_update": disnake.utils.utcnow()
        }

    @cleanup_loop.before_loop
    @stats_cleanup_loop.before_loop
    @update_stats.before_loop
    async def before_tasks(self):
        await self.wait_until_ready()


def run_web_dashboard():
    try:
        from web.dashboard import run_dashboard
        run_dashboard()
    except ImportError as e:
        print(f"❌ Web panel unavailable: {e}")
    except Exception as e:
        print(f"❌ Web panel startup error: {e}")


def load_all_cogs(bot_instance):
    loaded_count = 0
    cog_errors = []

    os.makedirs("cogs", exist_ok=True)

    for filename in os.listdir("./cogs"):
        if filename.endswith(".py") and filename != "__init__.py":
            cog_name = f"cogs.{filename[:-3]}"
            try:
                bot_instance.load_extension(cog_name)
                print(f"✅ Loaded cog: {filename}")
                loaded_count += 1
            except Exception as e:
                error_msg = f"❌ Error loading {filename}: {e}"
                print(error_msg)
                cog_errors.append(error_msg)

    print(f"📦 Total cogs loaded: {loaded_count}")

    if cog_errors:
        print("\n⚠️ Loading errors:")
        for error in cog_errors:
            print(f"   {error}")

    return loaded_count


# Create bot instance
bot = SecurityBot()


@bot.event
async def on_connect():
    print("🔗 Connection to Discord established...")
    load_all_cogs(bot)


@bot.event
async def on_guild_join(guild):
    print(f"🎉 Bot joined server: {guild.name} (ID: {guild.id})")


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return
    print(f"❌ Command error: {error}")


# Global slash command error handler
@bot.event
async def on_slash_command_error(inter: disnake.ApplicationCommandInteraction, error):
    """
    Global error handler for slash commands
    """
    try:
        # Log the error
        print(f"❌ Slash command error in '{inter.data.name}': {error}")
        print(f"Stack trace: {traceback.format_exc()}")

        # Handle specific error types
        if isinstance(error, commands.CommandInvokeError):
            original_error = getattr(error, 'original', error)

            # Handle database unpacking errors
            if isinstance(original_error, ValueError) and "too many values to unpack" in str(original_error):
                await inter.response.send_message(
                    "❌ Configuration error. Please make sure server setup is complete using `/setup` command.",
                    ephemeral=True,
                    delete_after=10
                )
                return

            # Handle missing permissions
            elif isinstance(original_error, disnake.Forbidden):
                await inter.response.send_message(
                    "❌ I don't have sufficient permissions to perform this action.",
                    ephemeral=True,
                    delete_after=10
                )
                return

            # Handle not found errors
            elif isinstance(original_error, disnake.NotFound):
                await inter.response.send_message(
                    "❌ The requested resource was not found.",
                    ephemeral=True,
                    delete_after=10
                )
                return

        # Handle command-specific errors
        elif isinstance(error, commands.MissingPermissions):
            await inter.response.send_message(
                "❌ You don't have permission to use this command.",
                ephemeral=True,
                delete_after=10
            )
            return

        elif isinstance(error, commands.BotMissingPermissions):
            await inter.response.send_message(
                "❌ I don't have the required permissions to execute this command.",
                ephemeral=True,
                delete_after=10
            )
            return

        elif isinstance(error, commands.BadArgument):
            await inter.response.send_message(
                "❌ Invalid arguments provided. Please check the command usage.",
                ephemeral=True,
                delete_after=10
            )
            return

        # Generic error response for unhandled errors
        if inter.response.is_done():
            await inter.followup.send(
                "❌ An unexpected error occurred while processing your command. Please try again later.",
                ephemeral=True,
                delete_after=10
            )
        else:
            await inter.response.send_message(
                "❌ An unexpected error occurred while processing your command. Please try again later.",
                ephemeral=True,
                delete_after=10
            )

        # Log to database if possible
        try:
            await bot.db.log_guild_event(
                inter.guild.id if inter.guild else 0,
                "SLASH_COMMAND_ERROR",
                f"{inter.data.name}: {type(error).__name__}: {str(error)}"
            )
        except:
            pass  # Don't let database errors break error handling

    except Exception as e:
        # Fallback error handling if the error handler itself fails
        print(f"❌ CRITICAL: Error in error handler: {e}")
        print(f"Original error was: {error}")


# Global user command error handler
@bot.event
async def on_user_command_error(inter: disnake.ApplicationCommandInteraction, error):
    """Error handler for user context menu commands"""
    await on_slash_command_error(inter, error)


# Global message command error handler
@bot.event
async def on_message_command_error(inter: disnake.ApplicationCommandInteraction, error):
    """Error handler for message context menu commands"""
    await on_slash_command_error(inter, error)


@bot.slash_command(description="Check bot functionality")
async def ping(inter: disnake.ApplicationCommandInteraction):
    embed = disnake.Embed(
        title="🏓 Pong!",
        description=f"Latency: {round(bot.latency * 1000, 2)}ms",
        color=disnake.Color.green()
    )
    await inter.response.send_message(embed=embed, ephemeral=True, delete_after=20)


@bot.slash_command(description="Show list of all commands")
async def help(inter: disnake.ApplicationCommandInteraction):
    embed = disnake.Embed(
        title="🛠️ Security Bot Command List",
        description="All available commands for server security management:",
        color=disnake.Color.blue()
    )

    embed.add_field(
        name="⚙️ Server Setup",
        value=(
            "`/setup` - Automatic role and channel setup\n"
            "`/setup_info` - Information about current setup\n"
            "`/setup_automod` - Auto-moderation setup\n"
        ),
        inline=False
    )

    embed.add_field(
        name="🛡️ Security",
        value=(
            "`/antiraid_settings` - Anti-raid protection setup\n"
            "`/raid_stats` - Join statistics\n"
        ),
        inline=False
    )

    embed.add_field(
        name="🚨 Moderation",
        value=(
            "`/report` - Report a user\n"
            "`/set_report_channel` - Set report channel\n"
        ),
        inline=False
    )

    embed.add_field(
        name="👑 Administrator",
        value=(
            "`/stats` - Bot statistics\n"
            "`/guild_stats` - Server statistics\n"
        ),
        inline=False
    )

    embed.add_field(
        name="🔧 Basic",
        value="`/ping` - Functionality check",
        inline=False
    )

    embed.set_footer(text="Use commands to manage your server security!")

    await inter.response.send_message(embed=embed, ephemeral=True, delete_after=60)


if __name__ == "__main__":
    web_thread = threading.Thread(target=run_web_dashboard, daemon=True)
    web_thread.start()

    token = os.getenv("BOT_TOKEN")

    if not token:
        print("❌ CRITICAL ERROR: BOT_TOKEN not found in .env file!")
        print("💡 Create .env file with content: BOT_TOKEN=your_bot_token_here")
        exit(1)

    print("🚀 Starting security bot...")

    try:
        bot.run(token)
    except disnake.LoginFailure:
        print("❌ Authentication error: invalid bot token")
    except KeyboardInterrupt:
        print("⏹️ Bot operation interrupted by user")
    except Exception as e:
        print(f"❌ Critical error during bot startup: {e}")