import os
import disnake
from disnake.ext import commands
from dotenv import load_dotenv

load_dotenv()


class TestBot(commands.Bot):
    def __init__(self):
        intents = disnake.Intents.all()
        super().__init__(
            command_prefix="!",
            intents=intents,
            test_guilds=[1016377815869960244]  # Ваш server ID
        )

    async def on_ready(self):
        print(f'✅ Bot {self.user} is ready!')

        # Проверяем команды
        commands_list = await self.tree.fetch_commands()
        print(f"📋 Global commands: {[cmd.name for cmd in commands_list]}")

        # Проверяем команды на тестовом сервере
        for guild in self.test_guilds:
            guild_commands = await self.tree.fetch_commands(guild=disnake.Object(guild))
            print(f"📋 Commands on guild {guild}: {[cmd.name for cmd in guild_commands]}")

        await self.close()


# Простая тестовая команда
@commands.slash_command(name="test", description="Test command")
async def test_command(inter: disnake.ApplicationCommandInteraction):
    await inter.response.send_message("Test command works!", ephemeral=True)


bot = TestBot()
bot.tree.add_command(test_command)

if __name__ == "__main__":
    token = os.getenv('DISCORD_TOKEN')
    if token:
        bot.run(token)
    else:
        print("❌ No token found")