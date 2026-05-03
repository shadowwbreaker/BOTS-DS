import disnake
from disnake.ext import commands
import datetime
from typing import Optional
import sqlite3
from main import MESSAGE_DELETE_TIMING


class ServerInfo(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.slash_command(name="serverinfo", description="Show server information")
    async def serverinfo(self, inter: disnake.ApplicationCommandInteraction):
        guild = inter.guild

        # Basic information
        embed = disnake.Embed(title=f"Server Information - {guild.name}", color=0x00ff00)

        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)

        # Statistics
        total_members = guild.member_count
        bots = len([m for m in guild.members if m.bot])
        humans = total_members - bots

        online = len([m for m in guild.members if m.status != disnake.Status.offline])
        text_channels = len(guild.text_channels)
        voice_channels = len(guild.voice_channels)
        categories = len(guild.categories)

        # Verification level (fixed version)
        verification_levels = {
            0: "None",
            1: "Low",
            2: "Medium",
            3: "High",
            4: "Highest"
        }
        verification_level = verification_levels.get(guild.verification_level.value, "Unknown")

        embed.add_field(name="Owner", value=guild.owner.mention if guild.owner else "Unknown", inline=True)
        embed.add_field(name="Server ID", value=guild.id, inline=True)
        embed.add_field(name="Created", value=f"<t:{int(guild.created_at.timestamp())}:D>", inline=True)

        embed.add_field(name="Members",
                        value=f"Total: {total_members}\nHumans: {humans}\nBots: {bots}\nOnline: ~{online}", inline=True)
        embed.add_field(name="Channels",
                        value=f"Text: {text_channels}\nVoice: {voice_channels}\nCategories: {categories}", inline=True)
        embed.add_field(name="Verification", value=verification_level, inline=True)

        embed.add_field(name="Roles", value=str(len(guild.roles)), inline=True)
        embed.add_field(name="Boosts", value=f"Tier: {guild.premium_tier}\nCount: {guild.premium_subscription_count}",
                        inline=True)

        await inter.response.send_message(embed=embed, delete_after=MESSAGE_DELETE_TIMING["info_commands"])

    @commands.slash_command(name="userinfo", description="Show user information")
    async def userinfo(self, inter: disnake.ApplicationCommandInteraction, member: Optional[disnake.Member] = None):
        target = member or inter.author
        guild = inter.guild

        embed = disnake.Embed(title=f"User Information - {target.display_name}", color=target.color)
        embed.set_thumbnail(url=target.display_avatar.url)

        # Basic information
        created_at = int(target.created_at.timestamp())
        joined_at = int(target.joined_at.timestamp()) if target.joined_at else "Unknown"

        # Status
        status = {
            disnake.Status.online: "🟢 Online",
            disnake.Status.idle: "🟡 Idle",
            disnake.Status.dnd: "🔴 Do Not Disturb",
            disnake.Status.offline: "⚫ Offline"
        }.get(target.status, "Unknown")

        # Roles
        roles = [role.mention for role in target.roles[1:]]  # Exclude @everyone
        roles_text = ", ".join(roles[:10]) if roles else "No roles"
        if len(roles) > 10:
            roles_text += f" and {len(roles) - 10} more..."

        embed.add_field(name="Name", value=f"{target.display_name} ({target})", inline=True)
        embed.add_field(name="ID", value=target.id, inline=True)
        embed.add_field(name="Status", value=status, inline=True)

        embed.add_field(name="Account Created", value=f"<t:{created_at}:D>\n(<t:{created_at}:R>)", inline=True)
        if joined_at != "Unknown":
            embed.add_field(name="Joined Server", value=f"<t:{joined_at}:D>\n(<t:{joined_at}:R>)", inline=True)
        else:
            embed.add_field(name="Joined Server", value="Unknown", inline=True)

        if target.top_role:
            embed.add_field(name="Highest Role", value=target.top_role.mention, inline=True)

        embed.add_field(name="Roles", value=roles_text, inline=False)

        # Level (if available)
        try:
            with sqlite3.connect("levels.db") as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT level, xp FROM users WHERE user_id = ? AND guild_id = ?",
                               (target.id, guild.id))
                result = cursor.fetchone()

            if result:
                level, xp = result
                embed.add_field(name="Level", value=f"Level: {level}\nXP: {xp}", inline=True)
        except:
            pass

        # Bot or human
        embed.add_field(name="Account Type", value="Bot" if target.bot else "Human", inline=True)

        await inter.response.send_message(embed=embed, delete_after=MESSAGE_DELETE_TIMING["info_commands"])


def setup(bot):
    bot.add_cog(ServerInfo(bot))