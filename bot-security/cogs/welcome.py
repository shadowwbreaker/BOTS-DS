import disnake
from disnake.ext import commands
import datetime


class WelcomeSystem(commands.Cog):
    """
    Welcome system for when the bot joins new servers
    """

    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_guild_join(self, guild: disnake.Guild):
        """
        Send welcome message when bot joins a new server
        """
        try:
            # Find the best channel to send welcome message
            welcome_channel = None

            # Try system channel first
            if guild.system_channel and guild.system_channel.permissions_for(guild.me).send_messages:
                welcome_channel = guild.system_channel
            else:
                # Try to find a general text channel
                for channel in guild.text_channels:
                    if (channel.permissions_for(guild.me).send_messages and
                            'general' in channel.name.lower()):
                        welcome_channel = channel
                        break

                # If no general channel found, use first available text channel
                if not welcome_channel:
                    for channel in guild.text_channels:
                        if channel.permissions_for(guild.me).send_messages:
                            welcome_channel = channel
                            break

            if not welcome_channel:
                print(f"❌ Could not find a suitable channel to send welcome message in {guild.name}")
                return

            # Create welcome embed
            embed = disnake.Embed(
                title="🛡️ Thank you for adding Security Bot!",
                description=(
                    "I'm an advanced security bot designed to protect your server from raids, "
                    "manage auto-moderation, and keep your community safe.\n\n"
                    "**To get started, please run the following setup commands:**"
                ),
                color=disnake.Color.blue(),
                timestamp=datetime.datetime.utcnow()
            )

            embed.add_field(
                name="⚙️ Initial Setup",
                value="• Use `/setup` to automatically create roles and channels\n• Use `/setup_automod` to configure auto-moderation",
                inline=False
            )

            embed.add_field(
                name="🛡️ Security Configuration",
                value="• Use `/antiraid_settings` to configure anti-raid protection\n• Use `/setup_info` to check current configuration",
                inline=False
            )

            embed.add_field(
                name="📊 Management",
                value="• Use `/help` to see all available commands\n• Use `/stats` to view bot statistics",
                inline=False
            )

            embed.add_field(
                name="🔧 Key Features",
                value="• **Anti-raid Protection** - Automatic detection of mass joins\n• **Account Age Verification** - Temporary roles for new accounts\n• **Auto-moderation** - Link filtering and content moderation\n• **Reporting System** - User reporting with ticket channels\n• **Comprehensive Logging** - Detailed security event tracking",
                inline=False
            )

            embed.set_footer(text="Need help? Use /help command for assistance")

            await welcome_channel.send(embed=embed)

            # Log the join
            print(f"✅ Sent welcome message to {guild.name}")

        except Exception as e:
            print(f"❌ Error sending welcome message to {guild.name}: {e}")


def setup(bot):
    bot.add_cog(WelcomeSystem(bot))