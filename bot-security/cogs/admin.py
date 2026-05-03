import disnake
from disnake.ext import commands
import datetime
from typing import Dict, Any


class AdminPanel(commands.Cog):
    """
    Administrator panel for bot management and statistics viewing.
    """

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    @commands.slash_command(name="stats")
    @commands.is_owner()
    async def stats(self, inter: disnake.ApplicationCommandInteraction):
        """Bot statistics for owner"""
        embed = disnake.Embed(title="📊 Bot Statistics", color=disnake.Color.blue())

        # General statistics
        embed.add_field(
            name="Servers",
            value=f"```{len(self.bot.guilds)}```",
            inline=True
        )
        embed.add_field(
            name="Users",
            value=f"```{len(self.bot.users)}```",
            inline=True
        )
        embed.add_field(
            name="Latency",
            value=f"```{round(self.bot.latency * 1000, 2)}ms```",
            inline=True
        )

        # Shard statistics
        if hasattr(self.bot, 'performance_stats') and self.bot.performance_stats:
            shard_info = []
            for shard_id, stats in self.bot.performance_stats.items():
                latency = stats.get('latency', 0)
                guilds = stats.get('guilds', 0)
                shard_info.append(f"Shard {shard_id}: {latency:.2f}ms - {guilds} servers")

            embed.add_field(
                name="Shards",
                value="```" + "\n".join(shard_info) + "```",
                inline=False
            )
        else:
            embed.add_field(
                name="Shards",
                value="```Shard statistics unavailable```",
                inline=False
            )

        # Monitoring statistics
        if hasattr(self.bot, 'monitoring'):
            monitoring_stats = self.bot.monitoring.get_bot_stats()
            embed.add_field(
                name="Uptime",
                value=f"```{monitoring_stats['uptime_days']}d {monitoring_stats['uptime_hours']}h```",
                inline=True
            )
            embed.add_field(
                name="Commands Processed",
                value=f"```{monitoring_stats['commands_processed']}```",
                inline=True
            )

        await inter.response.send_message(embed=embed)

    @commands.slash_command(name="guild_stats")
    @commands.is_owner()
    async def guild_stats(self, inter: disnake.ApplicationCommandInteraction, guild_id: str = None):
        """Statistics for specific server"""
        try:
            target_guild_id = int(guild_id) if guild_id else inter.guild.id
            guild = self.bot.get_guild(target_guild_id)

            if not guild:
                await inter.response.send_message("❌ Server not found!", ephemeral=True)
                return

            # Get server statistics
            stats = await self.db.get_guild_stats(target_guild_id, hours=24)

            embed = disnake.Embed(
                title=f"📊 Server Statistics {guild.name}",
                color=disnake.Color.green()
            )

            embed.add_field(name="Members", value=f"```{guild.member_count}```", inline=True)
            embed.add_field(name="Channels", value=f"```{len(guild.channels)}```", inline=True)
            embed.add_field(name="Roles", value=f"```{len(guild.roles)}```", inline=True)

            # Event statistics
            event_stats = "\n".join([f"{event_type}: {count}" for event_type, count, _ in stats])
            embed.add_field(
                name="Events in last 24h",
                value=f"```{event_stats if event_stats else 'No data'}```",
                inline=False
            )

            await inter.response.send_message(embed=embed)

        except ValueError:
            await inter.response.send_message("❌ Invalid server ID!", ephemeral=True)
        except Exception as e:
            await inter.response.send_message(f"❌ Error: {e}", ephemeral=True)

    # Команда system_info удалена отсюда


def setup(bot):
    bot.add_cog(AdminPanel(bot))