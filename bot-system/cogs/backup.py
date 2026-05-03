import disnake
from disnake.ext import commands
import sqlite3
import json
import datetime
import asyncio
from typing import Dict, List
from main import MESSAGE_DELETE_TIMING


class BackupSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.init_db()

    def init_db(self):
        with sqlite3.connect("backups.db") as conn:
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS backups (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    backup_data TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.commit()

    @commands.slash_command(name="backup", description="Manage server backups")
    async def backup(self, inter: disnake.ApplicationCommandInteraction):
        pass

    @backup.sub_command(name="create", description="Create a server backup")
    @commands.has_permissions(administrator=True)
    async def backup_create(self, inter: disnake.ApplicationCommandInteraction):
        await inter.response.defer()

        guild = inter.guild

        try:
            backup_data = {
                "guild_name": guild.name,
                "roles": await self.get_roles_data(guild),
                "channels": await self.get_channels_data(guild),
                "created_at": str(datetime.datetime.now())
            }

            with sqlite3.connect("backups.db") as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "INSERT INTO backups (guild_id, backup_data) VALUES (?, ?)",
                    (guild.id, json.dumps(backup_data))
                )
                backup_id = cursor.lastrowid
                conn.commit()

            embed = disnake.Embed(
                title="✅ Backup Created",
                description=f"Backup ID: `{backup_id}`",
                color=0x00ff00
            )
            message = await inter.edit_original_message(embed=embed)
            # Auto-delete after specified time
            await asyncio.sleep(MESSAGE_DELETE_TIMING["backup_commands"])
            try:
                await message.delete()
            except:
                pass  # Message might already be deleted

        except Exception as e:
            embed = disnake.Embed(
                title="❌ Error",
                description=f"Failed to create backup: {str(e)}",
                color=0xff0000
            )
            message = await inter.edit_original_message(embed=embed)
            # Auto-delete error after shorter time
            await asyncio.sleep(MESSAGE_DELETE_TIMING["error_messages"])
            try:
                await message.delete()
            except:
                pass

    async def get_roles_data(self, guild) -> List[Dict]:
        roles_data = []
        for role in guild.roles:
            if role.name != "@everyone" and not role.managed:  # Exclude managed roles (bots)
                roles_data.append({
                    "name": role.name,
                    "color": role.color.value,
                    "permissions": role.permissions.value,
                    "position": role.position,
                    "hoist": role.hoist,
                    "mentionable": role.mentionable
                })
        return roles_data

    async def get_channels_data(self, guild) -> List[Dict]:
        channels_data = []
        for channel in guild.channels:
            try:
                channel_data = {
                    "name": channel.name,
                    "type": str(channel.type),
                    "position": channel.position,
                    "category": channel.category.name if channel.category else None
                }

                if isinstance(channel, disnake.TextChannel):
                    channel_data["topic"] = channel.topic
                    channel_data["slowmode_delay"] = channel.slowmode_delay
                    channel_data["overwrites"] = await self.get_overwrites_data(channel)

                channels_data.append(channel_data)
            except Exception as e:
                print(f"Error processing channel {channel.name}: {e}")
                continue
        return channels_data

    async def get_overwrites_data(self, channel):
        overwrites = []
        for target, overwrite in channel.overwrites.items():
            try:
                overwrites.append({
                    "target_type": "role" if isinstance(target, disnake.Role) else "member",
                    "target_id": target.id,
                    "allow": overwrite.pair()[0].value,
                    "deny": overwrite.pair()[1].value
                })
            except Exception as e:
                print(f"Error processing permission overwrites: {e}")
                continue
        return overwrites

    @backup.sub_command(name="load", description="Restore server from backup")
    @commands.has_permissions(administrator=True)
    async def backup_load(self, inter: disnake.ApplicationCommandInteraction, backup_id: int):
        await inter.response.defer()

        try:
            with sqlite3.connect("backups.db") as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT backup_data FROM backups WHERE id = ? AND guild_id = ?",
                    (backup_id, inter.guild.id)
                )
                result = cursor.fetchone()

            if not result:
                embed = disnake.Embed(
                    title="❌ Backup Not Found",
                    description=f"Backup with ID {backup_id} not found for this server.",
                    color=0xff0000
                )
                message = await inter.edit_original_message(embed=embed)
                await asyncio.sleep(MESSAGE_DELETE_TIMING["error_messages"])
                try:
                    await message.delete()
                except:
                    pass
                return

            backup_data = json.loads(result[0])
            await self.restore_roles(inter.guild, backup_data["roles"])
            await self.restore_channels(inter.guild, backup_data["channels"])

            embed = disnake.Embed(
                title="✅ Server Restored",
                description=f"From backup #{backup_id}",
                color=0x00ff00
            )
            message = await inter.edit_original_message(embed=embed)
            # Auto-delete after specified time
            await asyncio.sleep(MESSAGE_DELETE_TIMING["backup_commands"])
            try:
                await message.delete()
            except:
                pass

        except Exception as e:
            embed = disnake.Embed(
                title="❌ Error",
                description=f"Failed to restore server: {str(e)}",
                color=0xff0000
            )
            message = await inter.edit_original_message(embed=embed)
            await asyncio.sleep(MESSAGE_DELETE_TIMING["error_messages"])
            try:
                await message.delete()
            except:
                pass

    async def restore_roles(self, guild, roles_data):
        existing_roles = {role.name: role for role in guild.roles}

        for role_data in roles_data:
            if role_data["name"] not in existing_roles:
                try:
                    await guild.create_role(
                        name=role_data["name"],
                        color=disnake.Color(role_data["color"]),
                        permissions=disnake.Permissions(role_data["permissions"]),
                        hoist=role_data["hoist"],
                        mentionable=role_data["mentionable"]
                    )
                except Exception as e:
                    print(f"Error creating role {role_data['name']}: {e}")

    async def restore_channels(self, guild, channels_data):
        existing_channels = {channel.name: channel for channel in guild.channels}

        for channel_data in channels_data:
            if channel_data["name"] not in existing_channels:
                if channel_data["type"] == "text":
                    await self.create_text_channel(guild, channel_data)

    async def create_text_channel(self, guild, channel_data):
        try:
            overwrites = {}
            for overwrite_data in channel_data.get("overwrites", []):
                if overwrite_data["target_type"] == "role":
                    target = guild.get_role(overwrite_data["target_id"])
                else:
                    target = guild.get_member(overwrite_data["target_id"])

                if target:
                    overwrites[target] = disnake.PermissionOverwrite(
                        allow=disnake.Permissions(overwrite_data["allow"]),
                        deny=disnake.Permissions(overwrite_data["deny"])
                    )

            await guild.create_text_channel(
                name=channel_data["name"],
                overwrites=overwrites,
                topic=channel_data.get("topic"),
                slowmode_delay=channel_data.get("slowmode_delay"),
                position=channel_data["position"]
            )
        except Exception as e:
            print(f"Error creating channel {channel_data['name']}: {e}")

    @backup.sub_command(name="list", description="List server backups")
    async def backup_list(self, inter: disnake.ApplicationCommandInteraction):
        with sqlite3.connect("backups.db") as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, created_at FROM backups WHERE guild_id = ? ORDER BY created_at DESC LIMIT 10",
                (inter.guild.id,)
            )
            results = cursor.fetchall()

        if not results:
            await inter.response.send_message("❌ No backups found!", ephemeral=True,
                                              delete_after=MESSAGE_DELETE_TIMING["error_messages"])
            return

        embed = disnake.Embed(title="📋 Recent Backups", color=0x00ff00)

        for backup_id, created_at in results:
            embed.add_field(
                name=f"Backup #{backup_id}",
                value=f"Created: {created_at}",
                inline=False
            )

        await inter.response.send_message(embed=embed, delete_after=MESSAGE_DELETE_TIMING["backup_commands"])


def setup(bot):
    bot.add_cog(BackupSystem(bot))