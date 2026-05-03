import disnake
from disnake.ext import commands
import asyncio


class SetupCog(commands.Cog):
    """
    Server automatic setup system
    """

    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db

    @commands.slash_command(
        name="setup",
        description="Automatic server setup (create roles and channels)"
    )
    @commands.has_permissions(administrator=True)
    async def setup_server(self, inter: disnake.ApplicationCommandInteraction):
        """
        Automatic creation of all necessary roles and channels for bot operation
        """
        await inter.response.defer(ephemeral=True)

        guild = inter.guild
        created_items = {
            "roles": [],
            "channels": []
        }

        try:
            # Create "Newbie" role
            newbie_role = await self._get_or_create_role(
                guild,
                "Newbie",
                disnake.Color.orange(),
                "Role for new accounts (less than 24 hours old)",
                permissions=disnake.Permissions(
                    read_messages=True,
                    send_messages=True,
                    read_message_history=True,
                    attach_files=False,
                    embed_links=False,
                    use_external_emojis=False
                )
            )
            created_items["roles"].append(newbie_role)

            # Create "Trusted" role
            trusted_role = await self._get_or_create_role(
                guild,
                "Trusted",
                disnake.Color.green(),
                "Role for trusted users (can post links)",
                permissions=disnake.Permissions(
                    read_messages=True,
                    send_messages=True,
                    embed_links=True,
                    attach_files=True,
                    use_external_emojis=True
                )
            )
            created_items["roles"].append(trusted_role)

            # Create category for moderation system
            mod_category = await self._get_or_create_category(
                guild,
                "Moderation System",
                "Category for moderation and logging channels"
            )

            # Create channel for logs
            logs_channel = await self._get_or_create_channel(
                guild,
                "logs",
                disnake.ChannelType.text,
                "Channel for bot logs and security events",
                category=mod_category,
                overwrites={
                    guild.default_role: disnake.PermissionOverwrite(read_messages=False),
                    guild.me: disnake.PermissionOverwrite(read_messages=True),
                    newbie_role: disnake.PermissionOverwrite(read_messages=False),
                    trusted_role: disnake.PermissionOverwrite(read_messages=True)
                }
            )
            created_items["channels"].append(logs_channel)

            # Create channel for reports
            reports_channel = await self._get_or_create_channel(
                guild,
                "reports",
                disnake.ChannelType.text,
                "Channel for user reports and moderation tickets",
                category=mod_category,
                overwrites={
                    guild.default_role: disnake.PermissionOverwrite(
                        read_messages=False,
                        send_messages=False
                    ),
                    guild.me: disnake.PermissionOverwrite(read_messages=True, send_messages=True),
                    newbie_role: disnake.PermissionOverwrite(
                        read_messages=False,
                        send_messages=False
                    ),
                    trusted_role: disnake.PermissionOverwrite(
                        read_messages=True,
                        send_messages=False
                    )
                }
            )
            created_items["channels"].append(reports_channel)

            # Save settings to database with report_channel_id
            await self.db.set_guild_settings(
                guild.id,
                log_channel_id=logs_channel.id,
                trusted_role_id=trusted_role.id,
                temp_role_id=newbie_role.id,
                report_channel_id=reports_channel.id  # НОВОЕ ПОЛЕ
            )

            # Create nice embed with results
            embed = await self._create_setup_embed(created_items, guild)
            await inter.followup.send(embed=embed, ephemeral=True, delete_after=60)

            # Send instructions to logs channel
            instructions_embed = await self._create_instructions_embed()
            await logs_channel.send(embed=instructions_embed)

        except Exception as e:
            error_embed = disnake.Embed(
                title="❌ Setup Error",
                description=f"Error occurred during server setup: {str(e)}",
                color=disnake.Color.red()
            )
            await inter.followup.send(embed=error_embed, ephemeral=True, delete_after=30)

    async def _get_or_create_role(self, guild: disnake.Guild, name: str, color: disnake.Color,
                                  reason: str, permissions: disnake.Permissions = None):
        """Create or get existing role"""
        # Find existing role
        existing_role = disnake.utils.get(guild.roles, name=name)
        if existing_role:
            return existing_role

        # Create new role
        role = await guild.create_role(
            name=name,
            color=color,
            permissions=permissions,
            reason=reason
        )
        return role

    async def _get_or_create_category(self, guild: disnake.Guild, name: str, reason: str):
        """Create or get existing category"""
        existing_category = disnake.utils.get(guild.categories, name=name)
        if existing_category:
            return existing_category

        category = await guild.create_category_channel(
            name=name,
            reason=reason
        )
        return category

    async def _get_or_create_channel(self, guild: disnake.Guild, name: str,
                                     channel_type: disnake.ChannelType, topic: str,
                                     category: disnake.CategoryChannel = None,
                                     overwrites: dict = None):
        """Create or get existing channel"""
        existing_channel = disnake.utils.get(guild.channels, name=name)
        if existing_channel:
            return existing_channel

        channel = await guild.create_text_channel(
            name=name,
            topic=topic,
            category=category,
            overwrites=overwrites,
            reason=f"Auto-created by setup command"
        )
        return channel

    async def _create_setup_embed(self, created_items: dict, guild: disnake.Guild):
        """Create embed with setup results"""
        embed = disnake.Embed(
            title="✅ Server Setup Complete!",
            description="All necessary roles and channels have been successfully created and configured.",
            color=disnake.Color.green(),
            timestamp=disnake.utils.utcnow()
        )

        # Add information about roles
        roles_text = "\n".join([f"• {role.mention}" for role in created_items["roles"]])
        embed.add_field(
            name="🛡️ Created Roles",
            value=roles_text if roles_text else "Not created",
            inline=False
        )

        # Add information about channels
        channels_text = "\n".join([f"• {channel.mention}" for channel in created_items["channels"]])
        embed.add_field(
            name="📋 Created Channels",
            value=channels_text if channels_text else "Not created",
            inline=False
        )

        # Add setup instructions
        embed.add_field(
            name="⚙️ Next Steps",
            value=(
                "1. Assign **Trusted** role to verified users\n"
                "2. **Newbie** role will be assigned automatically\n"
                "3. Configure anti-raid protection: `/antiraid_settings`\n"
                "4. Configure auto-moderation: `/setup_automod`\n"
                "5. All reports will be sent to the created reports channel"
            ),
            inline=False
        )

        embed.set_footer(text=f"Server: {guild.name}")
        return embed

    async def _create_instructions_embed(self):
        """Create embed with instructions for moderators"""
        embed = disnake.Embed(
            title="📖 System Usage Instructions",
            description="Welcome to the server security system!",
            color=disnake.Color.blue()
        )

        embed.add_field(
            name="🛡️ Roles",
            value=(
                "**Newbie** - automatically assigned to new accounts (<24 hours)\n"
                "**Trusted** - assigned to verified users (can post links)"
            ),
            inline=False
        )

        embed.add_field(
            name="📋 Channels",
            value=(
                "**#logs** - security logs and bot actions\n"
                "**#reports** - user reports via `/report`"
            ),
            inline=False
        )

        embed.add_field(
            name="⚙️ Main Commands",
            value=(
                "`/setup` - re-setup server\n"
                "`/antiraid_settings` - configure anti-raid protection\n"
                "`/setup_automod` - configure auto-moderation\n"
                "`/report` - report a user\n"
                "`/set_report_channel` - change report channel"
            ),
            inline=False
        )

        return embed

    @commands.slash_command(
        name="setup_info",
        description="Show information about current server setup"
    )
    @commands.has_permissions(manage_guild=True)
    async def setup_info(self, inter: disnake.ApplicationCommandInteraction):
        """Show current server configuration"""
        await inter.response.defer(ephemeral=True)

        guild = inter.guild
        settings = await self.db.get_guild_settings(guild.id)

        embed = disnake.Embed(
            title="📊 Current Server Setup",
            color=disnake.Color.blue()
        )

        if settings:
            # Correct unpacking for 8 values
            (log_channel_id, trusted_role_id, temp_role_id,
             min_age, temp_duration, anti_raid, automod, report_channel_id) = settings[:8]

            # Role information
            trusted_role = guild.get_role(trusted_role_id) if trusted_role_id else None
            temp_role = guild.get_role(temp_role_id) if temp_role_id else None

            roles_info = []
            if trusted_role:
                roles_info.append(f"**Trusted**: {trusted_role.mention}")
            if temp_role:
                roles_info.append(f"**Newbie**: {temp_role.mention}")

            embed.add_field(
                name="🛡️ Configured Roles",
                value="\n".join(roles_info) if roles_info else "Not configured",
                inline=False
            )

            # Channel information
            log_channel = guild.get_channel(log_channel_id) if log_channel_id else None
            report_channel = guild.get_channel(report_channel_id) if report_channel_id else None

            channels_info = []
            if log_channel:
                channels_info.append(f"**Logs**: {log_channel.mention}")
            if report_channel:
                channels_info.append(f"**Reports**: {report_channel.mention}")

            embed.add_field(
                name="📋 Configured Channels",
                value="\n".join(channels_info) if channels_info else "Not configured",
                inline=False
            )

            # Security settings
            settings_info = [
                f"**Anti-raid**: {'Enabled' if anti_raid else 'Disabled'}",
                f"**Auto-moderation**: {'Enabled' if automod else 'Disabled'}",
                f"**Min account age**: {min_age} hours",
                f"**Temporary role**: {temp_duration} hours"
            ]

            embed.add_field(
                name="⚙️ Security Settings",
                value="\n".join(settings_info),
                inline=False
            )
        else:
            embed.description = "Server not yet configured. Use `/setup` for initial setup."

        await inter.followup.send(embed=embed, ephemeral=True, delete_after=60)


def setup(bot):
    bot.add_cog(SetupCog(bot))