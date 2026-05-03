import disnake
from disnake.ext import commands
from main import MESSAGE_DELETE_TIMING


class General(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.setup_db()

    def setup_db(self):
        import sqlite3
        with sqlite3.connect("levels.db") as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS guild_welcome (
                    guild_id INTEGER PRIMARY KEY,
                    welcome_channel_id INTEGER,
                    welcome_message TEXT,
                    welcome_enabled BOOLEAN DEFAULT 1
                )
            """)
            conn.commit()

    @commands.Cog.listener()
    async def on_guild_join(self, guild):
        """Send welcome message when bot joins a server"""
        print(f"Bot joined new server: {guild.name} (ID: {guild.id})")

        # Try to send welcome message to system channel or first available text channel
        channel = None
        if guild.system_channel and guild.system_channel.permissions_for(guild.me).send_messages:
            channel = guild.system_channel
        else:
            # Find first text channel where bot can send messages
            for text_channel in guild.text_channels:
                if text_channel.permissions_for(guild.me).send_messages:
                    channel = text_channel
                    break

        if channel:
            embed = disnake.Embed(
                title="👋 Thanks for adding me to your server!",
                description="I'm a utility bot designed to help manage and analyze your Discord server.",
                color=0x00ff00
            )

            embed.add_field(
                name="📊 Server Statistics",
                value="• `/serverinfo` - Detailed server information\n• `/userinfo` - User information and stats",
                inline=False
            )

            embed.add_field(
                name="🎯 Level System",
                value="• Earn XP by sending messages (1 minute cooldown)\n• Use `/level` to check your progress\n• Use `/leaderboard` to see top users\n• Admins can set reward roles with `/level_role`",
                inline=False
            )

            embed.add_field(
                name="💾 Backup System",
                value="• Admins can use `/backup create` to save server settings\n• `/backup load` to restore from backup\n• `/backup list` to view recent backups",
                inline=False
            )

            embed.add_field(
                name="🛠️ Configuration",
                value="• Most messages auto-delete after 30-120 seconds to keep chats clean\n• Use `/help` anytime to see this information again\n• Admin commands require appropriate permissions",
                inline=False
            )

            embed.set_footer(text="Use /help to see all commands anytime!")

            try:
                await channel.send(embed=embed)

                # Save welcome settings
                import sqlite3
                with sqlite3.connect("levels.db") as conn:
                    cursor = conn.cursor()
                    cursor.execute("""
                        INSERT OR REPLACE INTO guild_welcome (guild_id, welcome_channel_id, welcome_message)
                        VALUES (?, ?, ?)
                    """, (guild.id, channel.id, "Default welcome message"))
                    conn.commit()

            except Exception as e:
                print(f"Could not send welcome message to {guild.name}: {e}")

    @commands.slash_command(name="help", description="Show all available commands and bot information")
    async def help(self, inter: disnake.ApplicationCommandInteraction):
        embed = disnake.Embed(
            title="🤖 Bot Help & Commands",
            description="Here's everything you need to know about using this bot:",
            color=0x00ff00
        )

        # Level System Explanation
        embed.add_field(
            name="🎯 How the Level System Works",
            value=(
                "**To level up and earn XP:**\n"
                "• Send messages in text channels\n"
                "• 1 minute cooldown between XP gains\n"
                "• Random XP between 5-15 per message (admins can change this)\n"
                "• Higher levels require more XP\n\n"
                "**Level rewards:**\n"
                "• Server admins can set roles for specific levels\n"
                "• Automatic role assignment when reaching levels\n"
                "• Compete for top spots on the leaderboard!"
            ),
            inline=False
        )

        # Command Categories
        embed.add_field(
            name="📊 Server Statistics Commands",
            value=(
                "`/serverinfo` - View detailed server statistics\n"
                "`/userinfo [user]` - Get information about a user\n"
                "`/help` - Show this help message"
            ),
            inline=False
        )

        embed.add_field(
            name="🎯 Level System Commands",
            value=(
                "`/level [user]` - Check your level and progress\n"
                "`/leaderboard` - View top 10 users by XP\n"
                "`/level_role` ⚠️ - Set role rewards for levels (Admin)\n"
                "`/level_settings` ⚠️ - Configure XP settings (Admin)"
            ),
            inline=False
        )

        embed.add_field(
            name="💾 Backup System Commands (Admin Only)",
            value=(
                "`/backup create` - Create server backup (roles & channels)\n"
                "`/backup load [id]` - Restore server from backup\n"
                "`/backup list` - View recent backups"
            ),
            inline=False
        )

        embed.add_field(
            name="⚙️ General Information",
            value=(
                "• Most messages auto-delete after some time\n"
                "• Level data is server-specific\n"
                "• Backups are stored securely in database\n"
                "• Admin commands require server permissions"
            ),
            inline=False
        )

        embed.set_footer(text="Need help? Contact the server administrators")

        await inter.response.send_message(embed=embed, ephemeral=True)

    @commands.slash_command(name="welcome", description="Configure welcome settings")
    @commands.has_permissions(administrator=True)
    async def welcome_config(self, inter: disnake.ApplicationCommandInteraction,
                             channel: disnake.TextChannel = None,
                             enabled: bool = None):
        """Configure welcome message settings"""
        import sqlite3

        if channel or enabled is not None:
            with sqlite3.connect("levels.db") as conn:
                cursor = conn.cursor()

                if channel and enabled is not None:
                    cursor.execute("""
                        INSERT OR REPLACE INTO guild_welcome 
                        (guild_id, welcome_channel_id, welcome_enabled) 
                        VALUES (?, ?, ?)
                    """, (inter.guild.id, channel.id, enabled))
                    message = f"Welcome messages {'enabled' if enabled else 'disabled'} in {channel.mention}"
                elif channel:
                    cursor.execute("""
                        INSERT OR REPLACE INTO guild_welcome 
                        (guild_id, welcome_channel_id) 
                        VALUES (?, ?)
                    """, (inter.guild.id, channel.id))
                    message = f"Welcome channel set to {channel.mention}"
                elif enabled is not None:
                    cursor.execute("""
                        UPDATE guild_welcome SET welcome_enabled = ? 
                        WHERE guild_id = ?
                    """, (enabled, inter.guild.id))
                    message = f"Welcome messages {'enabled' if enabled else 'disabled'}"

                conn.commit()

            embed = disnake.Embed(
                title="✅ Welcome Settings Updated",
                description=message,
                color=0x00ff00
            )
            await inter.response.send_message(embed=embed, delete_after=MESSAGE_DELETE_TIMING["info_commands"])
        else:
            # Show current settings
            with sqlite3.connect("levels.db") as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT welcome_channel_id, welcome_enabled FROM guild_welcome WHERE guild_id = ?",
                    (inter.guild.id,)
                )
                result = cursor.fetchone()

            if result:
                channel_id, enabled = result
                channel = inter.guild.get_channel(channel_id)
                status = "Enabled" if enabled else "Disabled"
                channel_text = channel.mention if channel else "Not set"
            else:
                status = "Not configured"
                channel_text = "Not set"

            embed = disnake.Embed(title="Welcome Settings", color=0x00ff00)
            embed.add_field(name="Status", value=status, inline=True)
            embed.add_field(name="Channel", value=channel_text, inline=True)
            embed.add_field(
                name="Usage",
                value="`/welcome channel:#channel enabled:true`",
                inline=False
            )

            await inter.response.send_message(embed=embed, delete_after=MESSAGE_DELETE_TIMING["info_commands"])


def setup(bot):
    bot.add_cog(General(bot))