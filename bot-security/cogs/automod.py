import disnake
from disnake.ext import commands
import re
import datetime
from database import Database


class AutoMod(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

        # Allowed domains
        self.allowed_domains = [
            'youtube.com', 'www.youtube.com', 'youtu.be',
            'twitch.tv', 'www.twitch.tv',
            'github.com', 'www.github.com',
            'discord.com', 'discord.gg',
            'wikipedia.org', 'www.wikipedia.org'
        ]

    @commands.Cog.listener()
    async def on_message(self, message: disnake.Message):
        """Link auto-moderation"""

        # Ignore bot messages and DM messages
        if message.author.bot or not message.guild:
            return

        # Check user permissions
        if await self._is_trusted_user(message.author):
            return

        # Find links in message
        urls = self._find_urls(message.content)
        if not urls:
            return

        # Check each link
        for url in urls:
            if not self._is_allowed_domain(url):
                await self._handle_bad_link(message, url)
                return

    def _find_urls(self, text: str) -> list:
        """Finds all URLs in text"""
        url_pattern = r'https?://[^\s]+'
        return re.findall(url_pattern, text)

    def _is_allowed_domain(self, url: str) -> bool:
        """Checks if domain is allowed"""
        for domain in self.allowed_domains:
            if domain in url:
                return True
        return False

    async def _is_trusted_user(self, user: disnake.Member) -> bool:
        """Checks if user has trusted role"""
        # Get server settings
        settings = await self.db.get_guild_settings(user.guild.id)
        if not settings:
            return False

        trusted_role_id = settings[1]  # Second element is trusted_role_id

        if trusted_role_id:
            trusted_role = user.guild.get_role(trusted_role_id)
            if trusted_role and trusted_role in user.roles:
                return True

        # Additional permission checks
        if user.guild_permissions.administrator:
            return True

        if user.guild_permissions.manage_messages:
            return True

        return False

    async def _handle_bad_link(self, message: disnake.Message, bad_url: str):
        """Handles prohibited link"""
        try:
            # Delete message
            await message.delete()

            # Send warning (auto-delete after 10 seconds)
            warning = await message.channel.send(
                f"{message.author.mention}, link posting is prohibited!",
                delete_after=10
            )

            # Log action
            await self._log_link_deletion(message, bad_url)

        except disnake.Forbidden:
            print(f"Insufficient permissions to delete message in {message.guild.name}")
        except disnake.NotFound:
            print("Message already deleted")
        except Exception as e:
            print(f"Error processing link: {e}")

    async def _log_link_deletion(self, message: disnake.Message, bad_url: str):
        """Logs link deletion"""
        settings = await self.db.get_guild_settings(message.guild.id)
        if not settings:
            return

        log_channel_id = settings[0]  # First element is log_channel_id
        if not log_channel_id:
            return

        log_channel = message.guild.get_channel(log_channel_id)
        if not log_channel:
            return

        embed = disnake.Embed(
            title="🔗 Link Removed",
            color=disnake.Color.red(),
            timestamp=datetime.datetime.utcnow()
        )

        embed.add_field(name="User", value=f"{message.author.mention} ({message.author.id})", inline=True)
        embed.add_field(name="Channel", value=message.channel.mention, inline=True)
        embed.add_field(name="Removed Link", value=f"`{bad_url[:50]}...`", inline=False)
        embed.add_field(name="Message", value=f"`{message.content[:100]}...`", inline=False)

        await log_channel.send(embed=embed)

    @commands.slash_command(
        name="setup_automod",
        description="Configure auto-moderation for server"
    )
    @commands.has_permissions(administrator=True)
    async def setup_automod(self, inter: disnake.ApplicationCommandInteraction,
                            log_channel: disnake.TextChannel = None,
                            trusted_role: disnake.Role = None,
                            temp_role: disnake.Role = None):
        """Configure bot parameters for server"""

        await inter.response.defer()

        await self.db.set_guild_settings(
            inter.guild.id,
            log_channel_id=log_channel.id if log_channel else None,
            trusted_role_id=trusted_role.id if trusted_role else None,
            temp_role_id=temp_role.id if temp_role else None
        )

        embed = disnake.Embed(
            title="⚙️ Settings Updated",
            color=disnake.Color.green()
        )

        if log_channel:
            embed.add_field(name="Log Channel", value=log_channel.mention, inline=True)
        if trusted_role:
            embed.add_field(name="Trusted Role", value=trusted_role.mention, inline=True)
        if temp_role:
            embed.add_field(name="Temporary Role", value=temp_role.mention, inline=True)

        await inter.followup.send(embed=embed, delete_after=30)


def setup(bot):
    bot.add_cog(AutoMod(bot))