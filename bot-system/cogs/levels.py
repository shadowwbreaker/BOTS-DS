import disnake
from disnake.ext import commands
import sqlite3
import random
import asyncio
from typing import Dict, List
from main import MESSAGE_DELETE_TIMING


class LevelSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.cooldown = commands.CooldownMapping.from_cooldown(1, 60, commands.BucketType.user)
        self.init_db()

    def init_db(self):
        with sqlite3.connect("levels.db") as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER,
                    guild_id INTEGER,
                    xp INTEGER DEFAULT 0,
                    level INTEGER DEFAULT 1,
                    PRIMARY KEY (user_id, guild_id)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS level_roles (
                    guild_id INTEGER,
                    level INTEGER,
                    role_id INTEGER,
                    PRIMARY KEY (guild_id, level)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS guild_settings (
                    guild_id INTEGER PRIMARY KEY,
                    xp_cooldown INTEGER DEFAULT 60,
                    xp_min INTEGER DEFAULT 5,
                    xp_max INTEGER DEFAULT 15
                )
            """)
            conn.commit()

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return

        bucket = self.cooldown.get_bucket(message)
        retry_after = bucket.update_rate_limit()

        if retry_after is None:
            # Get server settings
            with sqlite3.connect("levels.db") as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT xp_min, xp_max FROM guild_settings WHERE guild_id = ?", (message.guild.id,))
                result = cursor.fetchone()

            xp_min = result[0] if result else 5
            xp_max = result[1] if result else 15

            xp_to_add = random.randint(xp_min, xp_max)
            await self.add_xp(message.author, message.guild, xp_to_add)

    async def add_xp(self, user: disnake.Member, guild: disnake.Guild, xp: int):
        with sqlite3.connect("levels.db") as conn:
            cursor = conn.cursor()

            # Check if user exists
            cursor.execute("""
                INSERT OR IGNORE INTO users (user_id, guild_id, xp, level) 
                VALUES (?, ?, 0, 1)
            """, (user.id, guild.id))

            # Update XP
            cursor.execute("""
                UPDATE users SET xp = xp + ? 
                WHERE user_id = ? AND guild_id = ?
            """, (xp, user.id, guild.id))

            # Get current data
            cursor.execute("""
                SELECT xp, level FROM users 
                WHERE user_id = ? AND guild_id = ?
            """, (user.id, guild.id))
            result = cursor.fetchone()
            conn.commit()

        if result:
            current_xp, old_level = result
            new_level = self.calculate_level(current_xp)

            if new_level > old_level:
                await self.level_up(user, guild, new_level)
                with sqlite3.connect("levels.db") as conn:
                    cursor = conn.cursor()
                    cursor.execute("""
                        UPDATE users SET level = ? 
                        WHERE user_id = ? AND guild_id = ?
                    """, (new_level, user.id, guild.id))
                    conn.commit()

    def calculate_level(self, xp: int) -> int:
        return int(0.1 * (xp ** 0.5))

    def calculate_xp_for_level(self, level: int) -> int:
        return int((level / 0.1) ** 2)

    async def level_up(self, user: disnake.Member, guild: disnake.Guild, level: int):
        with sqlite3.connect("levels.db") as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT role_id FROM level_roles WHERE guild_id = ? AND level = ?", (guild.id, level))
            result = cursor.fetchone()

        if result:
            role = guild.get_role(result[0])
            if role and role < guild.me.top_role:  # Check if bot can assign the role
                try:
                    await user.add_roles(role)
                    embed = disnake.Embed(
                        title="🎉 Congratulations!",
                        description=f"{user.mention} reached level {level} and received the {role.mention} role!",
                        color=0x00ff00
                    )
                    # Find notification channel
                    channel = guild.system_channel
                    if not channel:
                        # Find first text channel where bot can send messages
                        for text_channel in guild.text_channels:
                            if text_channel.permissions_for(guild.me).send_messages:
                                channel = text_channel
                                break

                    if channel:
                        await channel.send(embed=embed, delete_after=MESSAGE_DELETE_TIMING["level_commands"])
                except disnake.Forbidden:
                    print(f"Cannot assign role {role.name} to user {user.name}")

    @commands.slash_command(name="level", description="Show your current level")
    async def level(self, inter: disnake.ApplicationCommandInteraction, member: disnake.Member = None):
        target = member or inter.author

        with sqlite3.connect("levels.db") as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT xp, level FROM users WHERE user_id = ? AND guild_id = ?",
                           (target.id, inter.guild.id))
            result = cursor.fetchone()

        if not result:
            await inter.response.send_message("❌ This user doesn't have a level yet!", ephemeral=True,
                                              delete_after=MESSAGE_DELETE_TIMING["error_messages"])
            return

        xp, level = result
        next_level_xp = self.calculate_xp_for_level(level + 1)
        current_level_xp = self.calculate_xp_for_level(level)
        progress = xp - current_level_xp
        needed = next_level_xp - current_level_xp
        percentage = (progress / needed) * 100 if needed > 0 else 0

        embed = disnake.Embed(title=f"Level - {target.display_name}", color=0x00ff00)
        embed.add_field(name="Level", value=level, inline=True)
        embed.add_field(name="XP", value=f"{xp}/{next_level_xp}", inline=True)
        embed.add_field(name="Progress", value=f"{percentage:.1f}%", inline=True)

        # Progress bar
        bars = 20
        filled_bars = int(percentage / 100 * bars)
        progress_bar = "█" * filled_bars + "░" * (bars - filled_bars)
        embed.add_field(name="Progress Bar", value=f"`{progress_bar}`", inline=False)

        embed.set_thumbnail(url=target.display_avatar.url)
        await inter.response.send_message(embed=embed, delete_after=MESSAGE_DELETE_TIMING["level_commands"])

    @commands.slash_command(name="leaderboard", description="Show top active users")
    async def leaderboard(self, inter: disnake.ApplicationCommandInteraction):
        with sqlite3.connect("levels.db") as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT user_id, xp, level FROM users 
                WHERE guild_id = ? 
                ORDER BY xp DESC 
                LIMIT 10
            """, (inter.guild.id,))
            results = cursor.fetchall()

        embed = disnake.Embed(title="🏆 Leaderboard", color=0xffd700)

        if not results:
            embed.description = "No level data yet!"
            await inter.response.send_message(embed=embed, delete_after=MESSAGE_DELETE_TIMING["level_commands"])
            return

        leaderboard_text = ""
        for idx, (user_id, xp, level) in enumerate(results, 1):
            user = self.bot.get_user(user_id)
            username = user.display_name if user else f"Unknown User ({user_id})"
            leaderboard_text += f"**{idx}.** {username} - Level {level} (XP: {xp})\n"

        embed.description = leaderboard_text
        await inter.response.send_message(embed=embed, delete_after=MESSAGE_DELETE_TIMING["level_commands"])

    @commands.slash_command(name="level_role", description="Add a role for a specific level")
    @commands.has_permissions(administrator=True)
    async def level_role(self, inter: disnake.ApplicationCommandInteraction, level: int, role: disnake.Role):
        if role >= inter.guild.me.top_role:
            await inter.response.send_message("❌ I cannot manage this role!", ephemeral=True,
                                              delete_after=MESSAGE_DELETE_TIMING["error_messages"])
            return

        with sqlite3.connect("levels.db") as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO level_roles (guild_id, level, role_id)
                VALUES (?, ?, ?)
            """, (inter.guild.id, level, role.id))
            conn.commit()

        embed = disnake.Embed(
            title="✅ Role Added",
            description=f"Role {role.mention} will be assigned when reaching level {level}",
            color=0x00ff00
        )
        await inter.response.send_message(embed=embed, delete_after=MESSAGE_DELETE_TIMING["level_commands"])

    @commands.slash_command(name="level_settings", description="Configure level system settings")
    @commands.has_permissions(administrator=True)
    async def level_settings(self, inter: disnake.ApplicationCommandInteraction,
                             xp_min: int = None, xp_max: int = None):
        if xp_min is not None and xp_max is not None:
            if xp_min < 0 or xp_max < xp_min:
                await inter.response.send_message(
                    "❌ Invalid XP values! Minimum must be >= 0 and maximum must be >= minimum.", ephemeral=True,
                    delete_after=MESSAGE_DELETE_TIMING["error_messages"])
                return

            with sqlite3.connect("levels.db") as conn:
                cursor = conn.cursor()
                # Check if settings already exist
                cursor.execute("SELECT * FROM guild_settings WHERE guild_id = ?", (inter.guild.id,))
                existing = cursor.fetchone()

                if existing:
                    # Update existing settings
                    cursor.execute("""
                        UPDATE guild_settings SET xp_min = ?, xp_max = ? 
                        WHERE guild_id = ?
                    """, (xp_min, xp_max, inter.guild.id))
                else:
                    # Insert new settings
                    cursor.execute("""
                        INSERT INTO guild_settings (guild_id, xp_min, xp_max) 
                        VALUES (?, ?, ?)
                    """, (inter.guild.id, xp_min, xp_max))

                conn.commit()

                # Verify the update
                cursor.execute("SELECT xp_min, xp_max FROM guild_settings WHERE guild_id = ?", (inter.guild.id,))
                result = cursor.fetchone()

                if result and result[0] == xp_min and result[1] == xp_max:
                    embed = disnake.Embed(
                        title="✅ Settings Updated",
                        description=f"XP per message: {xp_min}-{xp_max}",
                        color=0x00ff00
                    )
                    await inter.response.send_message(embed=embed, delete_after=MESSAGE_DELETE_TIMING["level_commands"])
                else:
                    await inter.response.send_message("❌ Failed to update settings!", ephemeral=True,
                                                      delete_after=MESSAGE_DELETE_TIMING["error_messages"])
        else:
            # Show current settings
            with sqlite3.connect("levels.db") as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT xp_min, xp_max FROM guild_settings WHERE guild_id = ?", (inter.guild.id,))
                result = cursor.fetchone()

            xp_min = result[0] if result else 5
            xp_max = result[1] if result else 15

            embed = disnake.Embed(title="Level System Settings", color=0x00ff00)
            embed.add_field(name="XP per Message", value=f"{xp_min}-{xp_max}", inline=True)
            embed.add_field(name="Cooldown", value="60 seconds", inline=True)
            embed.add_field(
                name="Usage",
                value="To change: `/level_settings xp_min:5 xp_max:15`",
                inline=False
            )

            await inter.response.send_message(embed=embed, delete_after=MESSAGE_DELETE_TIMING["level_commands"])


def setup(bot):
    bot.add_cog(LevelSystem(bot))