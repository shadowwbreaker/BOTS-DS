import disnake
from disnake.ext import commands
import aiosqlite
import json
import asyncio


class RoleManager(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.role_cache = {}
        self.db_lock = asyncio.Lock()

    @commands.slash_command(description="Setup role selection message")
    @commands.has_permissions(manage_roles=True)
    async def setup_roles(
            self,
            inter: disnake.ApplicationCommandInteraction,
            message: str,
            roles: str,
            channel: disnake.TextChannel = None
    ):
        """Setup role selection message with dropdown menu"""

        if not channel:
            channel = inter.channel

        # Parse roles from comma-separated string
        role_list = [role.strip() for role in roles.split(",") if role.strip()]

        if len(role_list) > 25:
            await inter.response.send_message("❌ Maximum 25 roles allowed!", ephemeral=True, delete_after=30.0)
            return

        # Verify roles exist with improved search
        valid_roles = []
        missing_roles = []

        for role_name in role_list:
            # Use case-insensitive search and strip whitespace
            role = await self.find_role_by_name(inter.guild, role_name.strip())
            if role:
                valid_roles.append(role)
            else:
                missing_roles.append(role_name)

        if missing_roles:
            await inter.response.send_message(
                f"❌ Roles not found: {', '.join(missing_roles)}\n"
                "Please create these roles first and ensure names match exactly.",
                ephemeral=True,
                delete_after=30.0
            )
            return

        # Create embed
        embed = disnake.Embed(
            title="🎭 Role Selection",
            description=message,
            color=0x00ff00
        )
        embed.set_footer(text="Select your roles from the dropdown below")

        # Create dropdown options
        options = []
        for i, role in enumerate(valid_roles[:25]):
            options.append(
                disnake.SelectOption(
                    label=role.name,
                    value=f"role_{role.id}",
                    description=f"Get the {role.name} role"
                )
            )

        # Create dropdown with unique custom_id per guild
        dropdown = disnake.ui.Select(
            placeholder="Select roles...",
            options=options,
            custom_id=f"role_selector_{inter.guild_id}",
            min_values=0,
            max_values=len(options)
        )

        view = disnake.ui.View(timeout=None)
        view.add_item(dropdown)

        await inter.response.send_message("✅ Role selection message created!", ephemeral=True, delete_after=30.0)
        role_message = await channel.send(embed=embed, view=view)

        # Store message and roles data
        await self.store_role_message(role_message.id, inter.guild_id, channel.id, valid_roles)
        await self.update_role_cache(inter.guild_id)

    async def find_role_by_name(self, guild, role_name):
        """Improved role finding with case-insensitive search"""
        # First try exact match
        role = disnake.utils.get(guild.roles, name=role_name)
        if role:
            return role

        # Try case-insensitive search
        for guild_role in guild.roles:
            if guild_role.name.lower() == role_name.lower():
                return guild_role

        # Try contains search (more flexible)
        for guild_role in guild.roles:
            if role_name.lower() in guild_role.name.lower():
                return guild_role

        return None

    async def store_role_message(self, message_id, guild_id, channel_id, roles):
        """Store role message data in database"""
        async with self.db_lock:
            async with aiosqlite.connect('bot_data.db') as conn:
                cursor = await conn.cursor()

                roles_data = json.dumps([role.id for role in roles])

                try:
                    await cursor.execute("PRAGMA table_info(role_messages)")
                    columns = [column[1] for column in await cursor.fetchall()]

                    if 'channel_id' in columns:
                        await cursor.execute('''
                            INSERT INTO role_messages 
                            (guild_id, message_id, channel_id, roles_data) 
                            VALUES (?, ?, ?, ?)
                        ''', (guild_id, message_id, channel_id, roles_data))
                    else:
                        await cursor.execute('''
                            INSERT INTO role_messages 
                            (guild_id, message_id, roles_data) 
                            VALUES (?, ?, ?)
                        ''', (guild_id, message_id, roles_data))

                except Exception as e:
                    print(f"Error storing role message: {e}")
                    await cursor.execute('''
                        INSERT OR REPLACE INTO role_messages 
                        (guild_id, message_id, roles_data) 
                        VALUES (?, ?, ?)
                    ''', (guild_id, message_id, roles_data))

                await conn.commit()

    async def update_role_cache(self, guild_id):
        """Update role cache for guild"""
        async with self.db_lock:
            async with aiosqlite.connect('bot_data.db') as conn:
                cursor = await conn.cursor()

                try:
                    await cursor.execute(
                        'SELECT message_id, roles_data FROM role_messages WHERE guild_id = ?',
                        (guild_id,)
                    )
                    results = await cursor.fetchall()
                    self.role_cache[guild_id] = {
                        row[0]: json.loads(row[1]) for row in results
                    }
                except Exception as e:
                    print(f"Error updating role cache: {e}")
                    self.role_cache[guild_id] = {}

    @commands.Cog.listener()
    async def on_dropdown(self, inter: disnake.MessageInteraction):
        """Handle role selection dropdown"""
        if not inter.component.custom_id.startswith("role_selector_"):
            return

        guild_id = int(inter.component.custom_id.split("_")[2])

        if guild_id != inter.guild_id:
            return

        if guild_id not in self.role_cache or inter.message.id not in self.role_cache[guild_id]:
            await self.update_role_cache(guild_id)

        role_ids = self.role_cache[guild_id].get(inter.message.id, [])

        if not role_ids:
            await inter.response.send_message("❌ Role data not found!", ephemeral=True, delete_after=30.0)
            return

        # Add/remove roles based on selection
        added_roles = []
        removed_roles = []
        errors = []

        for role_id in role_ids:
            role = inter.guild.get_role(role_id)
            if not role:
                errors.append(f"Role ID {role_id}")
                continue

            role_value = f"role_{role_id}"

            if role_value in inter.values:
                if role not in inter.author.roles:
                    try:
                        await inter.author.add_roles(role)
                        added_roles.append(role.name)
                    except Exception as e:
                        errors.append(f"Add {role.name}: {str(e)}")
            else:
                if role in inter.author.roles:
                    try:
                        await inter.author.remove_roles(role)
                        removed_roles.append(role.name)
                    except Exception as e:
                        errors.append(f"Remove {role.name}: {str(e)}")

        # Send response
        response = []
        if added_roles:
            response.append(f"✅ Added: {', '.join(added_roles)}")
        if removed_roles:
            response.append(f"❌ Removed: {', '.join(removed_roles)}")
        if errors:
            response.append(f"⚠️ Errors: {', '.join(errors[:3])}")

        if response:
            await inter.response.send_message("\n".join(response), ephemeral=True, delete_after=30.0)
        else:
            await inter.response.send_message("No changes made.", ephemeral=True, delete_after=10.0)

    @commands.slash_command(description="List role selection messages")
    async def role_messages(self, inter: disnake.ApplicationCommandInteraction):
        """List all role selection messages"""

        if inter.guild is None:
            await inter.response.send_message("❌ This command can only be used in a server.", ephemeral=True,
                                              delete_after=30.0)
            return

        async with aiosqlite.connect('bot_data.db') as conn:
            cursor = await conn.cursor()

            try:
                await cursor.execute(
                    'SELECT message_id, channel_id FROM role_messages WHERE guild_id = ?',
                    (inter.guild_id,)
                )
                results = await cursor.fetchall()

            except Exception as e:
                if "no such column: channel_id" in str(e):
                    await cursor.execute(
                        'SELECT message_id FROM role_messages WHERE guild_id = ?',
                        (inter.guild_id,)
                    )
                    results = await cursor.fetchall()

                    if not results:
                        await inter.response.send_message("❌ No role selection messages found.", ephemeral=True,
                                                          delete_after=30.0)
                        return

                    embed = disnake.Embed(
                        title="🎭 Role Selection Messages",
                        description="Found messages, but channel information is unavailable in current database.",
                        color=0x0099ff
                    )

                    for (message_id,) in results:
                        embed.add_field(
                            name=f"Message ID: {message_id}",
                            value="Channel information not available",
                            inline=False
                        )

                    await inter.response.send_message(embed=embed, ephemeral=True, delete_after=60.0)
                    return
                else:
                    raise e

            if not results:
                await inter.response.send_message("❌ No role selection messages found.", ephemeral=True, delete_after=30.0)
                return

            embed = disnake.Embed(title="🎭 Role Selection Messages", color=0x0099ff)

            for message_id, channel_id in results:
                channel = inter.guild.get_channel(channel_id)
                if channel:
                    embed.add_field(
                        name=f"Message in #{channel.name}",
                        value=f"[Jump to message](https://discord.com/channels/{inter.guild_id}/{channel_id}/{message_id})",
                        inline=False
                    )
                else:
                    embed.add_field(
                        name=f"Message ID: {message_id}",
                        value=f"Channel not found (ID: {channel_id})",
                        inline=False
                    )

            await inter.response.send_message(embed=embed, ephemeral=True, delete_after=60.0)


def setup(bot):
    bot.add_cog(RoleManager(bot))