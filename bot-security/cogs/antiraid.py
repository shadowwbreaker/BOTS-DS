import disnake
from disnake.ext import commands
import datetime
import asyncio
from typing import Optional
import traceback


class AntiRaid(commands.Cog):
    """
    Advanced anti-raid protection system.
    Supports per-server settings and extended logging.
    """

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        self.recent_joins = {}  # Cache for tracking recent joins

    async def log_error(self, error: Exception, context: str, guild_id: Optional[int] = None):
        """Centralized error logging method"""
        error_msg = f"❌ AntiRaid Error in {context}: {type(error).__name__}: {error}"
        print(error_msg)
        print(f"Stack trace: {traceback.format_exc()}")

        # Log to database if guild_id is available
        if guild_id:
            try:
                await self.db.log_guild_event(
                    guild_id,
                    "ANTIRAID_ERROR",
                    f"{context}: {type(error).__name__}"
                )
            except Exception as e:
                print(f"❌ Failed to log error to database: {e}")

    @commands.Cog.listener()
    async def on_member_join(self, member: disnake.Member):
        """
        Processing new member join with account age verification
        and mass raid protection.
        """
        try:
            guild = member.guild

            # Get server settings
            settings = await self.db.get_guild_settings(guild.id)
            if not settings:
                return  # Server not configured

            # Correct unpacking for 8 values
            (log_channel_id, trusted_role_id, temp_role_id,
             min_age_hours, temp_duration_hours, anti_raid_enabled,
             automod_links_enabled, report_channel_id) = settings[:8]

            # Check if anti-raid protection is enabled
            if not anti_raid_enabled:
                return

            # Update join statistics for mass raid protection
            await self._update_join_stats(guild.id)

            # Check account age
            account_age = datetime.datetime.utcnow() - member.created_at
            min_age_seconds = min_age_hours * 3600

            if account_age.total_seconds() < min_age_seconds:
                await self._handle_new_account(member, settings)

            # Log join
            await self._log_member_join(member, account_age, log_channel_id)

        except Exception as e:
            await self.log_error(e, "on_member_join", member.guild.id if member.guild else None)

    async def _update_join_stats(self, guild_id: int):
        """Update join statistics for mass raid detection."""
        try:
            now = datetime.datetime.utcnow()

            if guild_id not in self.recent_joins:
                self.recent_joins[guild_id] = []

            # Clear old records (older than 5 minutes)
            self.recent_joins[guild_id] = [
                join_time for join_time in self.recent_joins[guild_id]
                if (now - join_time).total_seconds() < 300
            ]

            # Add current time
            self.recent_joins[guild_id].append(now)

            # Check for mass join (more than 10 members in 5 minutes)
            if len(self.recent_joins[guild_id]) > 10:
                await self._handle_mass_join(guild_id)

        except Exception as e:
            await self.log_error(e, "_update_join_stats", guild_id)

    async def _handle_mass_join(self, guild_id: int):
        """Handle mass member join (possible raid)."""
        try:
            guild = self.bot.get_guild(guild_id)
            if not guild:
                return

            settings = await self.db.get_guild_settings(guild_id)
            if not settings:
                return

            log_channel_id = settings[0]

            # Log warning
            await self.db.log_guild_event(
                guild_id,
                "MASS_JOIN_ALERT",
                f"Detected {len(self.recent_joins[guild_id])} joins in 5 minutes"
            )

            # Send notification to log channel
            if log_channel_id:
                log_channel = guild.get_channel(log_channel_id)
                if log_channel and log_channel.permissions_for(guild.me).send_messages:
                    embed = disnake.Embed(
                        title="🚨 ATTENTION: Possible Raid",
                        description="Detected large number of new members in short time",
                        color=disnake.Color.red(),
                        timestamp=datetime.datetime.utcnow()
                    )
                    embed.add_field(
                        name="Join Count",
                        value=f"**{len(self.recent_joins[guild_id])}** in 5 minutes",
                        inline=True
                    )
                    embed.add_field(
                        name="Recommended Actions",
                        value="Check new members and enable slow mode if necessary",
                        inline=False
                    )

                    await log_channel.send(embed=embed)

        except Exception as e:
            await self.log_error(e, "_handle_mass_join", guild_id)

    async def _handle_new_account(self, member: disnake.Member, settings: tuple):
        """Handle new account with automatic temporary role assignment."""
        try:
            guild = member.guild
            (log_channel_id, trusted_role_id, temp_role_id,
             min_age_hours, temp_duration_hours, _, _, _) = settings

            # Find or create temporary role
            temp_role = None
            if temp_role_id:
                temp_role = guild.get_role(temp_role_id)

            if not temp_role:
                temp_role = await self._get_or_create_temp_role(guild)
                if temp_role:
                    await self.db.set_guild_settings(guild.id, temp_role_id=temp_role.id)

            if not temp_role:
                return  # Failed to create or find role

            # Assign temporary role
            await member.add_roles(
                temp_role,
                reason=f"New account (younger than {min_age_hours} hours)"
            )

            # Add to database for automatic removal
            await self.db.add_temporary_role(
                guild.id,
                member.id,
                temp_role.id,
                temp_duration_hours,
                f"Account created less than {min_age_hours} hours ago"
            )

            # Log action
            await self._log_temp_role_assignment(member, temp_role, min_age_hours, log_channel_id)

        except disnake.Forbidden:
            error_msg = f"❌ Insufficient permissions to assign role on server {guild.name}"
            print(error_msg)
            await self.log_error(Exception(error_msg), "_handle_new_account", member.guild.id)
        except Exception as e:
            await self.log_error(e, "_handle_new_account", member.guild.id)

    async def _get_or_create_temp_role(self, guild: disnake.Guild) -> Optional[disnake.Role]:
        """Create or get role for new accounts."""
        try:
            # Find existing role
            existing_role = disnake.utils.get(guild.roles, name="Newbie")
            if existing_role:
                return existing_role

            # Create new role with limited permissions
            role = await guild.create_role(
                name="Newbie",
                color=disnake.Color.orange(),
                reason="Role for new accounts",
                permissions=disnake.Permissions(
                    read_messages=True,
                    send_messages=True,
                    read_message_history=True,
                    attach_files=False,
                    embed_links=False,
                    use_external_emojis=False
                )
            )

            # Configure permissions for role in text channels
            for channel in guild.channels:
                if isinstance(channel, disnake.TextChannel):
                    try:
                        await channel.set_permissions(
                            role,
                            send_messages=True,
                            create_public_threads=False,
                            create_private_threads=False,
                            send_messages_in_threads=False,
                            embed_links=False,
                            attach_files=False,
                            add_reactions=True,
                            use_external_emojis=False
                        )
                    except disnake.Forbidden:
                        continue  # Skip channels without permissions
                    except Exception as e:
                        print(f"⚠️ Failed to set permissions in channel {channel.name}: {e}")
                        continue

            return role

        except disnake.Forbidden as e:
            error_msg = f"❌ Insufficient permissions to create role on server {guild.name}"
            print(error_msg)
            await self.log_error(Exception(error_msg), "_get_or_create_temp_role", guild.id)
            return None
        except Exception as e:
            await self.log_error(e, "_get_or_create_temp_role", guild.id)
            return None

    async def _log_member_join(self, member: disnake.Member, account_age: datetime.timedelta,
                               log_channel_id: Optional[int]):
        """Log member join."""
        try:
            if not log_channel_id:
                return

            log_channel = member.guild.get_channel(log_channel_id)
            if not log_channel:
                return

            # Determine embed color based on account age
            color = disnake.Color.green() if account_age.days > 30 else \
                disnake.Color.orange() if account_age.days > 7 else \
                    disnake.Color.red()

            embed = disnake.Embed(
                title="📥 Member Joined",
                color=color,
                timestamp=datetime.datetime.utcnow()
            )

            embed.add_field(name="Member", value=f"{member.mention} (`{member.id}`)", inline=True)
            embed.add_field(name="Account Created", value=f"<t:{int(member.created_at.timestamp())}:R>", inline=True)
            embed.add_field(name="Account Age", value=f"{account_age.days} days", inline=True)
            embed.set_thumbnail(url=member.display_avatar.url)

            await log_channel.send(embed=embed)
            await self.db.log_guild_event(member.guild.id, "MEMBER_JOIN", f"{member.id}")

        except Exception as e:
            await self.log_error(e, "_log_member_join", member.guild.id)

    async def _log_temp_role_assignment(self, member: disnake.Member, role: disnake.Role,
                                        min_age_hours: int, log_channel_id: Optional[int]):
        """Log temporary role assignment to new account."""
        try:
            if not log_channel_id:
                return

            log_channel = member.guild.get_channel(log_channel_id)
            if not log_channel:
                return

            embed = disnake.Embed(
                title="🛡️ Anti-Raid Protection",
                description="New account detected",
                color=disnake.Color.orange(),
                timestamp=datetime.datetime.utcnow()
            )

            embed.add_field(name="Member", value=f"{member.mention} (`{member.id}`)", inline=False)
            embed.add_field(name="Account Created", value=f"<t:{int(member.created_at.timestamp())}:R>", inline=True)
            embed.add_field(name="Role Assigned", value=role.mention, inline=True)
            embed.add_field(name="Minimum Age", value=f"{min_age_hours} hours", inline=True)
            embed.add_field(name="Reason", value="Account too new", inline=False)
            embed.set_thumbnail(url=member.display_avatar.url)

            await log_channel.send(embed=embed)
            await self.db.log_guild_event(
                member.guild.id,
                "TEMP_ROLE_ASSIGNED",
                f"{member.id} - {role.id}"
            )

        except Exception as e:
            await self.log_error(e, "_log_temp_role_assignment", member.guild.id)

    @commands.slash_command(
        name="antiraid_settings",
        description="Configure anti-raid protection for server"
    )
    @commands.has_permissions(administrator=True)
    async def antiraid_settings(self, inter: disnake.ApplicationCommandInteraction,
                                enabled: bool = None,
                                min_age_hours: int = None,
                                temp_duration_hours: int = None):
        """Configure anti-raid protection parameters"""

        try:
            await inter.response.defer(ephemeral=True)

            updates = {}
            if enabled is not None:
                updates['anti_raid_enabled'] = enabled
            if min_age_hours is not None:
                if min_age_hours < 1 or min_age_hours > 720:  # 1 hour to 30 days
                    await inter.followup.send("❌ Minimum age must be between 1 and 720 hours", ephemeral=True, delete_after=10)
                    return
                updates['min_account_age_hours'] = min_age_hours
            if temp_duration_hours is not None:
                if temp_duration_hours < 1 or temp_duration_hours > 168:  # 1 hour to 1 week
                    await inter.followup.send("❌ Temporary role duration must be between 1 and 168 hours", ephemeral=True, delete_after=10)
                    return
                updates['temp_role_duration_hours'] = temp_duration_hours

            if updates:
                await self.db.set_guild_settings(inter.guild.id, **updates)

                embed = disnake.Embed(
                    title="⚙️ Anti-raid Settings Updated",
                    color=disnake.Color.green()
                )

                for key, value in updates.items():
                    embed.add_field(
                        name=key.replace('_', ' ').title(),
                        value=str(value),
                        inline=True
                    )

                await inter.followup.send(embed=embed, ephemeral=True, delete_after=30)

            else:
                await inter.followup.send(
                    "Specify at least one parameter to change (enabled, min_age_hours, temp_duration_hours)",
                    ephemeral=True,
                    delete_after=10
                )

        except Exception as e:
            await self.log_error(e, "antiraid_settings", inter.guild.id)
            await inter.followup.send("❌ An error occurred while updating settings", ephemeral=True, delete_after=10)

    @antiraid_settings.error
    async def antiraid_settings_error(self, inter: disnake.ApplicationCommandInteraction, error):
        """Error handler for antiraid_settings command"""
        if isinstance(error, commands.BadArgument):
            await inter.response.send_message("❌ Invalid parameter type provided", ephemeral=True, delete_after=10)
        elif isinstance(error, commands.MissingPermissions):
            await inter.response.send_message("❌ You need administrator permissions to use this command", ephemeral=True, delete_after=10)
        else:
            await self.log_error(error, "antiraid_settings_error", inter.guild.id)
            await inter.response.send_message("❌ An unexpected error occurred", ephemeral=True, delete_after=10)

    @commands.slash_command(
        name="raid_stats",
        description="Show join statistics for last 24 hours"
    )
    @commands.has_permissions(manage_guild=True)
    async def raid_stats(self, inter: disnake.ApplicationCommandInteraction):
        """Get join statistics for server"""

        try:
            await inter.response.defer()

            stats = await self.db.get_guild_stats(inter.guild.id, hours=24)

            embed = disnake.Embed(
                title="📊 Anti-Raid Statistics",
                description="For last 24 hours",
                color=disnake.Color.blue()
            )

            join_count = 0
            temp_role_count = 0

            for event_type, count, data in stats:
                if event_type == "MEMBER_JOIN":
                    join_count = count
                elif event_type == "TEMP_ROLE_ASSIGNED":
                    temp_role_count = count

            embed.add_field(name="Total Joins", value=join_count, inline=True)
            embed.add_field(name="Temporary Roles Assigned", value=temp_role_count, inline=True)
            embed.add_field(name="Active Raids", value="0", inline=True)  # Can be improved

            # Add information about current settings
            settings = await self.db.get_guild_settings(inter.guild.id)
            if settings:
                # Correct unpacking for 8 values
                (log_channel_id, trusted_role_id, temp_role_id, min_age,
                 temp_duration, enabled, automod, report_channel_id) = settings[:8]
                embed.add_field(
                    name="Current Settings",
                    value=f"Protection: {'On' if enabled else 'Off'}\nMin Age: {min_age}h\nRole Duration: {temp_duration}h",
                    inline=False
                )

            await inter.followup.send(embed=embed, delete_after=30)

        except Exception as e:
            await self.log_error(e, "raid_stats", inter.guild.id)
            await inter.followup.send("❌ An error occurred while retrieving statistics", ephemeral=True, delete_after=10)


def setup(bot):
    bot.add_cog(AntiRaid(bot))