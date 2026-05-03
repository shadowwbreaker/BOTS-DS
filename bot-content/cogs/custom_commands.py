import disnake
from disnake.ext import commands
import sqlite3

class CustomCommands(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.slash_command(
        name="add_command",
        description="Create a custom command"
    )
    @commands.has_permissions(manage_messages=True)
    async def add_command(
            self,
            inter: disnake.ApplicationCommandInteraction,
            name: str,
            response: str
    ):
        cursor = self.bot.db_connection.cursor()

        try:
            cursor.execute('''
                INSERT OR REPLACE INTO custom_commands 
                (guild_id, command_name, response)
                VALUES (?, ?, ?)
            ''', (inter.guild_id, name.lower(), response))

            self.bot.db_connection.commit()

            await inter.response.send_message(
                f"✅ Command `{name}` added! Use `/command {name}` to execute it.",
                ephemeral=True
            )
        except sqlite3.Error as e:
            await inter.response.send_message(
                f"❌ Database error: {e}",
                ephemeral=True
            )

    @commands.slash_command(
        name="command",
        description="Execute a custom command"
    )
    async def custom_command(
            self,
            inter: disnake.ApplicationCommandInteraction,
            name: str
    ):
        cursor = self.bot.db_connection.cursor()

        try:
            cursor.execute('''
                SELECT response FROM custom_commands 
                WHERE guild_id = ? AND command_name = ?
            ''', (inter.guild.id, name.lower()))

            result = cursor.fetchone()

            if result:
                response = result[0]
                response = response.replace('{user}', inter.author.mention)
                response = response.replace('{guild}', inter.guild.name)
                response = response.replace('{channel}', inter.channel.mention)
                response = response.replace('{member_count}', str(inter.guild.member_count))

                await inter.response.send_message(response)
            else:
                await inter.response.send_message(
                    f"Command `{name}` not found. Use `/list_commands` to see available commands.",
                    ephemeral=True
                )
        except sqlite3.Error as e:
            await inter.response.send_message(
                f"❌ Database error: {e}",
                ephemeral=True
            )

    @commands.slash_command(
        name="list_commands",
        description="Show all custom commands for this server"
    )
    async def list_commands(self, inter: disnake.ApplicationCommandInteraction):
        cursor = self.bot.db_connection.cursor()

        try:
            cursor.execute('''
                SELECT command_name, response FROM custom_commands 
                WHERE guild_id = ?
            ''', (inter.guild.id,))

            commands = cursor.fetchall()

            if commands:
                embed = disnake.Embed(
                    title=f"Custom Commands for {inter.guild.name}",
                    color=0x3498db
                )

                for cmd_name, response in commands:
                    embed.add_field(
                        name=f"/command {cmd_name}",
                        value=response[:100] + "..." if len(response) > 100 else response,
                        inline=False
                    )

                await inter.response.send_message(embed=embed)
            else:
                await inter.response.send_message(
                    "This server has no custom commands yet. Use `/add_command` to create one!",
                    ephemeral=True
                )
        except sqlite3.Error as e:
            await inter.response.send_message(
                f"❌ Database error: {e}",
                ephemeral=True
            )

    @commands.slash_command(
        name="delete_command",
        description="Delete a custom command"
    )
    @commands.has_permissions(manage_messages=True)
    async def delete_command(
            self,
            inter: disnake.ApplicationCommandInteraction,
            name: str
    ):
        cursor = self.bot.db_connection.cursor()

        try:
            cursor.execute('''
                DELETE FROM custom_commands 
                WHERE guild_id = ? AND command_name = ?
            ''', (inter.guild.id, name.lower()))

            self.bot.db_connection.commit()

            if cursor.rowcount > 0:
                await inter.response.send_message(
                    f"✅ Command `{name}` deleted.",
                    ephemeral=True
                )
            else:
                await inter.response.send_message(
                    f"Command `{name}` not found.",
                    ephemeral=True
                )
        except sqlite3.Error as e:
            await inter.response.send_message(
                f"❌ Database error: {e}",
                ephemeral=True
            )

def setup(bot):
    bot.add_cog(CustomCommands(bot))