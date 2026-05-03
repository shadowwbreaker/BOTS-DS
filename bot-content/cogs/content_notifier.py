import disnake
from disnake.ext import commands, tasks
import aiohttp
import sqlite3
import os
import re
from datetime import datetime


class ContentNotifier(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.setup_tasks()

    def setup_tasks(self):
        """Setup and start background tasks"""
        # Twitch setup
        twitch_client_id = os.getenv('TWITCH_CLIENT_ID')
        twitch_client_secret = os.getenv('TWITCH_CLIENT_SECRET')

        if twitch_client_id and twitch_client_secret:
            if not self.twitch_check.is_running():
                self.twitch_check.start()
            print("✅ Twitch notifications enabled")
        else:
            print("❌ Twitch credentials not found - Twitch notifications disabled")

    def cog_unload(self):
        """Stop tasks when cog is unloaded"""
        if hasattr(self, 'twitch_check') and self.twitch_check.is_running():
            self.twitch_check.cancel()

    @commands.slash_command(
        name="add_notifier",
        description="Add Twitch channel tracking"
    )
    @commands.has_permissions(manage_messages=True)
    async def add_notifier(
            self,
            inter: disnake.ApplicationCommandInteraction,
            channel: disnake.TextChannel,
            source_url: str,
            platform: str = commands.Param(choices=["twitch"])
    ):
        """Add channel tracking"""
        if not await self.validate_source_url(source_url, platform):
            await inter.response.send_message(
                f"❌ Invalid {platform} URL. Please provide a valid channel URL.",
                ephemeral=True
            )
            return

        cursor = self.bot.db_connection.cursor()
        try:
            cursor.execute('''
                INSERT OR REPLACE INTO notifiers 
                (guild_id, platform, channel_id, source_url, last_content_id)
                VALUES (?, ?, ?, ?, ?)
            ''', (inter.guild_id, platform, channel.id, source_url, ''))

            self.bot.db_connection.commit()

            await inter.response.send_message(
                f"✅ {platform.capitalize()} tracking added for {channel.mention}\n"
                f"**URL:** {source_url}",
                ephemeral=True
            )
        except sqlite3.Error as e:
            await inter.response.send_message(
                f"❌ Database error: {e}",
                ephemeral=True
            )

    async def validate_source_url(self, url: str, platform: str) -> bool:
        """Validate source URL"""
        if platform == "twitch":
            twitch_patterns = [
                r'(?:https?://)?(?:www\.)?twitch\.tv/[a-zA-Z0-9_]+'
            ]
            return any(re.search(pattern, url, re.IGNORECASE) for pattern in twitch_patterns)
        return False

    @tasks.loop(minutes=10)
    async def twitch_check(self):
        """Check for new Twitch streams"""
        twitch_client_id = os.getenv('TWITCH_CLIENT_ID')
        twitch_client_secret = os.getenv('TWITCH_CLIENT_SECRET')

        if not twitch_client_id or not twitch_client_secret:
            return

        try:
            access_token = await self.get_twitch_access_token()
            if not access_token:
                return

            cursor = self.bot.db_connection.cursor()
            cursor.execute('SELECT * FROM notifiers WHERE platform = "twitch"')
            notifiers = cursor.fetchall()

            for notifier in notifiers:
                if len(notifier) >= 7:
                    (id, guild_id, platform, channel_id, source_url,
                     last_content_id, last_check) = notifier[:7]

                    username = self.extract_twitch_username(source_url)
                    if not username:
                        continue

                    stream_data = await self.get_twitch_stream(username, access_token)
                    if stream_data and stream_data['id'] != last_content_id:
                        await self.send_twitch_notification(guild_id, channel_id, stream_data)

                        cursor.execute(
                            'UPDATE notifiers SET last_content_id = ?, last_check = CURRENT_TIMESTAMP WHERE id = ?',
                            (stream_data['id'], id)
                        )
                        self.bot.db_connection.commit()

        except Exception as e:
            print(f"❌ Twitch check error: {e}")

    async def get_twitch_access_token(self):
        """Get access token for Twitch API"""
        twitch_client_id = os.getenv('TWITCH_CLIENT_ID')
        twitch_client_secret = os.getenv('TWITCH_CLIENT_SECRET')

        try:
            async with aiohttp.ClientSession() as session:
                url = "https://id.twitch.tv/oauth2/token"
                data = {
                    'client_id': twitch_client_id,
                    'client_secret': twitch_client_secret,
                    'grant_type': 'client_credentials'
                }

                async with session.post(url, data=data) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data.get('access_token')
                    return None
        except Exception as e:
            return None

    async def get_twitch_stream(self, username: str, access_token: str):
        """Get information about current stream"""
        twitch_client_id = os.getenv('TWITCH_CLIENT_ID')

        try:
            async with aiohttp.ClientSession() as session:
                headers = {
                    'Client-ID': twitch_client_id,
                    'Authorization': f'Bearer {access_token}'
                }

                # First get user ID
                user_url = f"https://api.twitch.tv/helix/users?login={username}"
                async with session.get(user_url, headers=headers) as response:
                    if response.status != 200:
                        return None

                    user_data = await response.json()
                    if not user_data.get('data'):
                        return None

                    user_id = user_data['data'][0]['id']

                # Check active streams
                stream_url = f"https://api.twitch.tv/helix/streams?user_id={user_id}"
                async with session.get(stream_url, headers=headers) as response:
                    if response.status == 200:
                        stream_data = await response.json()
                        if stream_data.get('data'):
                            stream = stream_data['data'][0]
                            return {
                                'id': stream['id'],
                                'title': stream['title'],
                                'game_name': stream.get('game_name', 'Just Chatting'),
                                'viewer_count': stream['viewer_count'],
                                'thumbnail_url': stream['thumbnail_url'].format(width=1920, height=1080),
                                'user_name': stream['user_name'],
                                'started_at': stream['started_at']
                            }
                    return None
        except Exception as e:
            return None

    async def send_twitch_notification(self, guild_id, channel_id, stream_data):
        """Send notification about new stream"""
        try:
            guild = self.bot.get_guild(guild_id)
            if not guild:
                return

            channel = guild.get_channel(channel_id)
            if not channel:
                return

            embed = disnake.Embed(
                title=stream_data['title'],
                description=f"Playing **{stream_data['game_name']}**",
                color=0x9146FF,
                url=f"https://twitch.tv/{stream_data['user_name']}"
            )

            embed.set_author(name=stream_data['user_name'])
            embed.set_thumbnail(url=stream_data['thumbnail_url'])
            embed.timestamp = datetime.now()

            embed.add_field(
                name="👥 Viewers",
                value=f"{stream_data['viewer_count']:,}",
                inline=True
            )

            embed.add_field(
                name="🔴 Status",
                value="Live Now",
                inline=True
            )

            await channel.send(
                f"🎮 **{stream_data['user_name']} is now live on Twitch!**",
                embed=embed
            )
            print(f"✅ Twitch notification sent to {guild.name}")

        except Exception as e:
            print(f"❌ Error sending Twitch notification: {e}")

    def extract_twitch_username(self, url):
        """Extract Twitch username from URL"""
        match = re.search(r'twitch\.tv/([a-zA-Z0-9_]+)', url, re.IGNORECASE)
        return match.group(1) if match else None

    @commands.slash_command(
        name="list_notifiers",
        description="Show all active channel trackers"
    )
    async def list_notifiers(self, inter: disnake.ApplicationCommandInteraction):
        """Show active trackers"""
        cursor = self.bot.db_connection.cursor()
        try:
            cursor.execute('''
                SELECT platform, channel_id, source_url, last_check FROM notifiers 
                WHERE guild_id = ?
            ''', (inter.guild.id,))

            notifiers = cursor.fetchall()

            if notifiers:
                embed = disnake.Embed(
                    title="📡 Active Channel Trackers",
                    color=0x3498db
                )

                for platform, channel_id, source_url, last_check in notifiers:
                    channel = self.bot.get_channel(channel_id)
                    channel_mention = channel.mention if channel else f"Channel {channel_id}"

                    status = "✅ Active"
                    if platform == "twitch" and not (
                            os.getenv('TWITCH_CLIENT_ID') and os.getenv('TWITCH_CLIENT_SECRET')):
                        status = "❌ No API Keys"

                    embed.add_field(
                        name=f"{platform.upper()} - {channel_mention}",
                        value=f"**URL:** {source_url}\n**Status:** {status}\n**Last Check:** {last_check}",
                        inline=False
                    )

                await inter.response.send_message(embed=embed, ephemeral=True)
            else:
                await inter.response.send_message(
                    "No active trackers. Use `/add_notifier` to add one.",
                    ephemeral=True
                )
        except sqlite3.Error as e:
            await inter.response.send_message(
                f"❌ Database error: {e}",
                ephemeral=True
            )

    @commands.slash_command(
        name="clear_notifiers",
        description="Remove all Twitch trackers from this server"
    )
    @commands.has_permissions(manage_messages=True)
    async def clear_notifiers(self, inter: disnake.ApplicationCommandInteraction):
        """Remove all trackers from current server"""
        cursor = self.bot.db_connection.cursor()
        try:
            # Count how many trackers we're about to delete
            cursor.execute('SELECT COUNT(*) FROM notifiers WHERE guild_id = ?', (inter.guild.id,))
            count = cursor.fetchone()[0]

            if count == 0:
                await inter.response.send_message(
                    "❌ No trackers found to remove from this server.",
                    ephemeral=True
                )
                return

            # Delete all trackers for this guild
            cursor.execute('DELETE FROM notifiers WHERE guild_id = ?', (inter.guild.id,))
            self.bot.db_connection.commit()

            await inter.response.send_message(
                f"✅ Successfully removed {count} tracker(s) from this server.",
                ephemeral=True
            )
            print(f"✅ Removed {count} notifiers from guild {inter.guild.name}")

        except sqlite3.Error as e:
            await inter.response.send_message(
                f"❌ Database error: {e}",
                ephemeral=True
            )


def setup(bot):
    bot.add_cog(ContentNotifier(bot))