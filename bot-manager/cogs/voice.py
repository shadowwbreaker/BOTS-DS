import disnake
from disnake.ext import commands
import sqlite3
import asyncio
from datetime import datetime
import aiosqlite


class VoiceManager(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.temp_channels = {}
        self.cleanup_tasks = {}
        self.db_lock = asyncio.Lock()  # Блокировка для конкурентного доступа

    @commands.slash_command(description="Setup voice channel creator system")
    @commands.has_permissions(manage_channels=True)
    async def setup_voice(
            self,
            inter: disnake.ApplicationCommandInteraction,
            creator_channel: disnake.VoiceChannel = commands.Param(
                description="Select voice channel that will create temporary channels"
            ),
            category: disnake.CategoryChannel = commands.Param(
                default=None,
                description="Category where temporary channels will be created (optional)"
            ),
            max_channels: int = commands.Param(
                default=10,
                description="Maximum number of temporary channels (1-50)",
                gt=0,
                le=50
            ),
            channel_name: str = commands.Param(
                default="🎙️ {user}'s Room",
                description="Channel name template. Use {user} for username"
            )
    ):
        """Setup voice channel creator system with customizable options"""

        try:
            async with self.db_lock:
                async with aiosqlite.connect('bot_data.db') as conn:
                    cursor = await conn.cursor()

                    await cursor.execute(
                        'DELETE FROM voice_creators WHERE guild_id = ?',
                        (inter.guild_id,)
                    )

                    await cursor.execute('''
                        INSERT INTO voice_creators 
                        (guild_id, creator_channel_id, category_id, max_channels, channel_name_template)
                        VALUES (?, ?, ?, ?, ?)
                    ''', (
                        inter.guild_id,
                        creator_channel.id,
                        category.id if category else None,
                        max_channels,
                        channel_name
                    ))

                    await conn.commit()

            embed = disnake.Embed(
                title="🎤 Voice System Setup Complete",
                description="Voice channel creator has been successfully configured!",
                color=0x00ff00
            )

            embed.add_field(
                name="Creator Channel",
                value=creator_channel.mention,
                inline=True
            )

            if category:
                embed.add_field(
                    name="Category",
                    value=category.name,
                    inline=True
                )

            embed.add_field(
                name="Max Channels",
                value=str(max_channels),
                inline=True
            )

            embed.add_field(
                name="Channel Name Template",
                value=channel_name,
                inline=False
            )

            embed.set_footer(
                text="Users joining the creator channel will get their own temporary channel"
            )

            await inter.response.send_message(embed=embed, delete_after=60.0)

        except Exception as e:
            await inter.response.send_message(
                f"❌ Error setting up voice system: {e}",
                ephemeral=True,
                delete_after=30.0
            )

    @commands.slash_command(description="Check current voice system configuration")
    async def voice_info(self, inter: disnake.ApplicationCommandInteraction):
        """Check voice system configuration"""

        try:
            async with self.db_lock:
                async with aiosqlite.connect('bot_data.db') as conn:
                    cursor = await conn.cursor()

                    await cursor.execute('''
                        SELECT creator_channel_id, category_id, max_channels, channel_name_template 
                        FROM voice_creators WHERE guild_id = ?
                    ''', (inter.guild_id,))

                    result = await cursor.fetchone()

            if not result:
                embed = disnake.Embed(
                    title="🎤 Voice System",
                    description="Voice system is not configured on this server.",
                    color=0xff0000
                )
                embed.add_field(
                    name="Setup",
                    value="Use `/setup_voice` to configure the voice channel system",
                    inline=False
                )
                await inter.response.send_message(embed=embed, ephemeral=True, delete_after=60.0)
                return

            creator_channel_id, category_id, max_channels, name_template = result

            embed = disnake.Embed(
                title="🎤 Voice System Configuration",
                color=0x0099ff
            )

            creator_channel = inter.guild.get_channel(creator_channel_id)
            if creator_channel:
                embed.add_field(
                    name="Creator Channel",
                    value=creator_channel.mention,
                    inline=True
                )
            else:
                embed.add_field(
                    name="Creator Channel",
                    value="❌ Channel not found",
                    inline=True
                )

            if category_id:
                category = inter.guild.get_channel(category_id)
                if category:
                    embed.add_field(
                        name="Category",
                        value=category.name,
                        inline=True
                    )

            embed.add_field(
                name="Max Channels",
                value=str(max_channels),
                inline=True
            )

            embed.add_field(
                name="Name Template",
                value=name_template,
                inline=False
            )

            current_temp = len([
                c for c in inter.guild.voice_channels
                if c.id in self.temp_channels and self.temp_channels[c.id]['guild'] == inter.guild_id
            ])

            embed.add_field(
                name="Current Temp Channels",
                value=str(current_temp),
                inline=True
            )

            embed.add_field(
                name="Available Slots",
                value=str(max_channels - current_temp),
                inline=True
            )

            await inter.response.send_message(embed=embed, delete_after=60.0)

        except Exception as e:
            await inter.response.send_message(
                f"❌ Error getting voice info: {e}",
                ephemeral=True,
                delete_after=30.0
            )

    @commands.slash_command(description="Remove voice system configuration")
    @commands.has_permissions(manage_channels=True)
    async def remove_voice(self, inter: disnake.ApplicationCommandInteraction):
        """Remove voice system configuration"""

        try:
            temp_channels_to_delete = []

            async with self.db_lock:
                async with aiosqlite.connect('bot_data.db') as conn:
                    cursor = await conn.cursor()

                    await cursor.execute(
                        'DELETE FROM voice_creators WHERE guild_id = ?',
                        (inter.guild_id,)
                    )

                    await cursor.execute(
                        'SELECT channel_id FROM temp_channels WHERE guild_id = ?',
                        (inter.guild_id,)
                    )

                    temp_channels_result = await cursor.fetchall()
                    temp_channels_to_delete = [row[0] for row in temp_channels_result]

                    await cursor.execute(
                        'DELETE FROM temp_channels WHERE guild_id = ?',
                        (inter.guild_id,)
                    )

                    await conn.commit()

            # Удаляем временные каналы вне блокировки БД
            deleted_count = 0
            for channel_id in temp_channels_to_delete:
                channel = inter.guild.get_channel(channel_id)
                if channel and channel.id in self.temp_channels:
                    try:
                        await channel.delete(reason="Voice system removed")
                        del self.temp_channels[channel_id]
                        deleted_count += 1
                    except Exception as e:
                        print(f"Error deleting channel {channel_id}: {e}")

            embed = disnake.Embed(
                title="🎤 Voice System Removed",
                description="Voice channel creator system has been disabled.",
                color=0x00ff00
            )

            if deleted_count > 0:
                embed.add_field(
                    name="Channels Cleaned",
                    value=f"Deleted {deleted_count} temporary channels",
                    inline=False
                )

            await inter.response.send_message(embed=embed, delete_after=60.0)

        except Exception as e:
            await inter.response.send_message(
                f"❌ Error removing voice system: {e}",
                ephemeral=True,
                delete_after=30.0
            )

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        """Handle voice channel creation and cleanup"""
        try:
            if after.channel:
                await self.handle_channel_join(member, after.channel)

            if before.channel:
                await self.handle_channel_leave(member, before.channel)
        except Exception as e:
            print(f"Error in voice state update: {e}")

    async def handle_channel_join(self, member, channel):
        """Handle user joining a voice channel"""
        try:
            async with self.db_lock:
                async with aiosqlite.connect('bot_data.db') as conn:
                    cursor = await conn.cursor()
                    await cursor.execute('''
                        SELECT creator_channel_id, category_id, max_channels, channel_name_template 
                        FROM voice_creators WHERE guild_id = ?
                    ''', (channel.guild.id,))

                    result = await cursor.fetchone()

            if not result:
                return

            creator_channel_id, category_id, max_channels, name_template = result

            if channel.id == creator_channel_id:
                await self.create_temp_channel(member, channel, category_id, max_channels, name_template)
        except Exception as e:
            print(f"Error in handle_channel_join: {e}")

    async def create_temp_channel(self, member, creator_channel, category_id, max_channels, name_template):
        """Create temporary voice channel for user"""
        try:
            # Считаем активные каналы в памяти
            guild_temp_channels = len([
                c for c in self.temp_channels.values()
                if c['guild'] == member.guild.id
            ])

            if guild_temp_channels >= max_channels:
                try:
                    await member.send(
                        "❌ Maximum number of temporary channels reached. "
                        "Please try again later."
                    )
                    await member.move_to(None)
                except:
                    pass
                return

            category = member.guild.get_channel(category_id) if category_id else creator_channel.category

            channel_name = name_template.replace("{user}", member.display_name)

            counter = 1
            base_name = channel_name
            while any(v.get('name', '') == channel_name for v in self.temp_channels.values()):
                channel_name = f"{base_name} {counter}"
                counter += 1

            # БЕЗОПАСНЫЕ права доступа
            overwrites = {
                member.guild.default_role: disnake.PermissionOverwrite(
                    view_channel=True,
                    connect=False
                ),
                member: disnake.PermissionOverwrite(
                    connect=True,
                    speak=True,
                    stream=True,
                    view_channel=True,
                    # УБРАНЫ опасные permissions
                ),
                member.guild.me: disnake.PermissionOverwrite(
                    connect=True,
                    manage_channels=True,
                    view_channel=True,
                    move_members=True
                )
            }

            temp_channel = await member.guild.create_voice_channel(
                name=channel_name,
                category=category,
                overwrites=overwrites,
                reason="Temporary voice channel creation"
            )

            self.temp_channels[temp_channel.id] = {
                'owner': member.id,
                'guild': member.guild.id,
                'name': channel_name,
                'created_at': datetime.utcnow()
            }

            # Сохраняем в БД без блокировки (уже есть db_lock)
            async with self.db_lock:
                async with aiosqlite.connect('bot_data.db') as conn:
                    cursor = await conn.cursor()
                    await cursor.execute('''
                        INSERT INTO temp_channels 
                        (guild_id, owner_id, channel_id, parent_channel_id)
                        VALUES (?, ?, ?, ?)
                    ''', (
                        member.guild.id,
                        member.id,
                        temp_channel.id,
                        creator_channel.id
                    ))
                    await conn.commit()

            await member.move_to(temp_channel)

            try:
                await member.send(
                    f"🎤 Your temporary voice channel **{channel_name}** has been created!\n"
                    f"You can invite friends to join you. "
                    f"The channel will be automatically deleted when everyone leaves."
                )
            except:
                pass

        except Exception as e:
            print(f"Error creating temp channel: {e}")
            try:
                await member.send(
                    "❌ Error creating your voice channel. "
                    "Please contact an administrator."
                )
            except:
                pass

    async def handle_channel_leave(self, member, channel):
        """Handle user leaving a voice channel"""
        try:
            if channel.id in self.temp_channels:
                if len(channel.members) == 0:
                    await self.schedule_channel_cleanup(channel)
        except Exception as e:
            print(f"Error in handle_channel_leave: {e}")

    async def schedule_channel_cleanup(self, channel):
        """Schedule channel cleanup after 1 minute"""
        try:
            if channel.id in self.cleanup_tasks:
                self.cleanup_tasks[channel.id].cancel()

            async def cleanup():
                await asyncio.sleep(60)  # Ждем 1 минуту

                try:
                    # Проверяем, пуст ли канал
                    channel_obj = self.bot.get_channel(channel.id)
                    if channel_obj and len(channel_obj.members) == 0:
                        # Удаляем из БД
                        async with self.db_lock:
                            async with aiosqlite.connect('bot_data.db') as conn:
                                cursor = await conn.cursor()
                                await cursor.execute(
                                    'DELETE FROM temp_channels WHERE channel_id = ?',
                                    (channel.id,)
                                )
                                await conn.commit()

                        # Удаляем канал
                        await channel_obj.delete(reason="Temporary channel cleanup")

                        # Очищаем кэш
                        if channel.id in self.temp_channels:
                            del self.temp_channels[channel.id]
                        if channel.id in self.cleanup_tasks:
                            del self.cleanup_tasks[channel.id]

                except Exception as e:
                    print(f"Error during channel cleanup: {e}")

            self.cleanup_tasks[channel.id] = asyncio.create_task(cleanup())

        except Exception as e:
            print(f"Error scheduling cleanup: {e}")

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        """Handle channel deletion"""
        try:
            if channel.id in self.temp_channels:
                async with self.db_lock:
                    async with aiosqlite.connect('bot_data.db') as conn:
                        cursor = await conn.cursor()
                        await cursor.execute(
                            'DELETE FROM temp_channels WHERE channel_id = ?',
                            (channel.id,)
                        )
                        await conn.commit()

                if channel.id in self.temp_channels:
                    del self.temp_channels[channel.id]

                if channel.id in self.cleanup_tasks:
                    self.cleanup_tasks[channel.id].cancel()
                    del self.cleanup_tasks[channel.id]

        except Exception as e:
            print(f"Error in channel delete handler: {e}")


def setup(bot):
    bot.add_cog(VoiceManager(bot))