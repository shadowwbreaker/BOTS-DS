import disnake
from disnake.ext import commands
import datetime
from database import Database


class ReportSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    @commands.slash_command(
        name="report",
        description="Report a user"
    )
    async def report(self, inter: disnake.ApplicationCommandInteraction,
                     user: disnake.Member,
                     reason: str):
        """User reporting system"""

        await inter.response.defer(ephemeral=True)

        # Get server settings
        settings = await self.db.get_guild_settings(inter.guild.id)
        if not settings:
            await inter.followup.send("❌ Server settings not configured. Please use `/setup` first.", ephemeral=True,
                                      delete_after=10)
            return

        # Correct unpacking for 8 values
        (log_channel_id, trusted_role_id, temp_role_id, min_age_hours,
         temp_duration_hours, anti_raid_enabled, automod_links_enabled,
         report_channel_id) = settings[:8]

        # Check if report channel is configured
        if not report_channel_id:
            await inter.followup.send(
                "❌ Report channel is not configured. Please use `/setup` or `/set_report_channel` first.",
                ephemeral=True, delete_after=10)
            return

        # Get the report channel
        report_channel = inter.guild.get_channel(report_channel_id)
        if not report_channel:
            await inter.followup.send(
                "❌ Configured report channel not found. Please reconfigure using `/setup` or `/set_report_channel`.",
                ephemeral=True, delete_after=10)
            return

        # Check if bot has permissions to send messages in the report channel
        if not report_channel.permissions_for(inter.guild.me).send_messages:
            await inter.followup.send(
                "❌ I don't have permission to send messages in the report channel. Please contact server administrator.",
                ephemeral=True, delete_after=10)
            return

        try:
            # Send report message to the dedicated report channel
            embed = await self._create_report_embed(inter, user, reason)
            message = await report_channel.send(embed=embed)

            # Add management reactions
            await message.add_reaction("✅")
            await message.add_reaction("❌")

            await inter.followup.send("✅ Your report has been sent to moderators!", ephemeral=True, delete_after=10)

            # Log to main log channel if exists and is different from report channel
            if log_channel_id and log_channel_id != report_channel.id:
                log_channel = inter.guild.get_channel(log_channel_id)
                if log_channel and log_channel.permissions_for(inter.guild.me).send_messages:
                    log_embed = await self._create_report_embed(inter, user, reason)
                    log_embed.set_footer(text=f"Report channel: #{report_channel.name}")
                    await log_channel.send(embed=log_embed)

        except Exception as e:
            await inter.followup.send("❌ Failed to send report. Please try again later.", ephemeral=True,
                                      delete_after=10)
            print(f"Error sending report: {e}")

    async def _create_report_embed(self, inter: disnake.ApplicationCommandInteraction,
                                   reported_user: disnake.Member, reason: str) -> disnake.Embed:
        """Creates embed for report"""
        embed = disnake.Embed(
            title="🚨 New Report",
            color=disnake.Color.red(),
            timestamp=datetime.datetime.utcnow()
        )

        embed.add_field(
            name="👤 Reported by",
            value=f"{inter.user.mention} (`{inter.user.id}`)",
            inline=True
        )

        embed.add_field(
            name="🔍 Reported User",
            value=f"{reported_user.mention} (`{reported_user.id}`)",
            inline=True
        )

        embed.add_field(
            name="📅 Reporter Account Created",
            value=f"<t:{int(inter.user.created_at.timestamp())}:R>",
            inline=True
        )

        embed.add_field(
            name="📅 Reported Account Created",
            value=f"<t:{int(reported_user.created_at.timestamp())}:R>",
            inline=True
        )

        embed.add_field(
            name="📝 Reason",
            value=reason,
            inline=False
        )

        embed.add_field(
            name="🕒 Submission Time",
            value=f"<t:{int(datetime.datetime.utcnow().timestamp())}:F>",
            inline=False
        )

        embed.set_footer(text=f"Report ID: {inter.id}")
        embed.set_thumbnail(url=reported_user.display_avatar.url)

        return embed

    @commands.slash_command(
        name="set_report_channel",
        description="Set the channel for receiving reports"
    )
    @commands.has_permissions(administrator=True)
    async def set_report_channel(self, inter: disnake.ApplicationCommandInteraction,
                                 channel: disnake.TextChannel):
        """Manually set the report channel"""

        await inter.response.defer(ephemeral=True)

        try:
            await self.db.set_guild_settings(inter.guild.id, report_channel_id=channel.id)

            embed = disnake.Embed(
                title="✅ Report Channel Updated",
                description=f"All reports will now be sent to {channel.mention}",
                color=disnake.Color.green()
            )

            await inter.followup.send(embed=embed, ephemeral=True, delete_after=30)

        except Exception as e:
            await inter.followup.send("❌ Failed to update report channel settings.", ephemeral=True, delete_after=10)
            print(f"Error setting report channel: {e}")

    @report.error
    async def report_error(self, inter: disnake.ApplicationCommandInteraction, error):
        """Error handler for report command"""
        if isinstance(error, commands.CommandInvokeError):
            await inter.response.send_message(
                "❌ Configuration error. Please make sure server setup is complete.",
                ephemeral=True,
                delete_after=10
            )
        else:
            await inter.response.send_message(
                f"❌ An unexpected error occurred: {str(error)}",
                ephemeral=True,
                delete_after=10
            )


def setup(bot):
    bot.add_cog(ReportSystem(bot))