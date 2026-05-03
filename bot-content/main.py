import os
import disnake
from disnake.ext import commands
from dotenv import load_dotenv
import sqlite3

load_dotenv()


class Bot(commands.Bot):
    def __init__(self):
        intents = disnake.Intents.all()

        command_sync_flags = commands.CommandSyncFlags(
            sync_commands=True,
            sync_commands_debug=True,
            sync_global_commands=True,
            sync_guild_commands=True
        )

        super().__init__(
            command_prefix="!",
            intents=intents,
            command_sync_flags=command_sync_flags
        )
        self.db_connection = sqlite3.connect('bot.db', check_same_thread=False)
        self.init_db()

    def init_db(self):
        cursor = self.db_connection.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS custom_commands (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                command_name TEXT,
                response TEXT,
                UNIQUE(guild_id, command_name)
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS notifiers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER,
                platform TEXT,
                channel_id INTEGER,
                source_url TEXT,
                last_content_id TEXT,
                last_check TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                message_id TEXT
            )
        ''')

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS welcome_tracker (
                guild_id INTEGER PRIMARY KEY,
                welcome_sent BOOLEAN DEFAULT FALSE
            )
        ''')

        # Новая таблица для хранения информации о кнопках эмбедов
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS embed_buttons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_id TEXT UNIQUE,
                guild_id INTEGER,
                channel_id INTEGER,
                more_info_text TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        self.db_connection.commit()
        print("✅ Database initialized successfully")

    async def on_ready(self):
        print(f'✅ Bot {self.user} is online!')
        print(f'📊 Connected to {len(self.guilds)} servers')

        # Set bot status
        activity = disnake.Activity(
            type=disnake.ActivityType.watching,
            name="content on server | /help"
        )
        await self.change_presence(activity=activity, status=disnake.Status.online)

        # Load cogs
        await self.load_cogs()

    async def load_cogs(self):
        """Load all cogs"""
        cogs = [
            "custom_commands",
            "embed_manager",
            "help_system",
            "content_notifier",
            "info_system"
        ]

        for cog in cogs:
            try:
                self.load_extension(f'cogs.{cog}')
                print(f'✅ Loaded cog: {cog}')
            except Exception as e:
                print(f'❌ Error loading {cog}.py: {e}')

    async def on_guild_join(self, guild):
        """Send welcome message when bot joins a new server"""
        print(f"🎉 Bot joined new guild: {guild.name}")
        await self.send_welcome_message(guild)

    async def send_welcome_message(self, guild):
        """Send welcome message to new server"""
        try:
            cursor = self.db_connection.cursor()
            cursor.execute(
                'SELECT 1 FROM welcome_tracker WHERE guild_id = ?',
                (guild.id,)
            )
            result = cursor.fetchone()

            if result:
                return

            channel = await self.find_welcome_channel(guild)

            if channel:
                embed = disnake.Embed(
                    title="🎉 Thanks for adding me!",
                    description="I'm a content management bot with embed creation, custom commands, and Twitch stream notifications.",
                    color=0x00ff00
                )

                embed.add_field(
                    name="🚀 Getting Started",
                    value="• Use `/help` for commands\n• Use `/status` for bot info\n• Ensure I have proper permissions",
                    inline=False
                )

                embed.add_field(
                    name="✨ Features",
                    value="• Embed messages\n• Custom commands\n• Twitch stream notifications",
                    inline=False
                )

                embed.set_footer(text="Use /help for more information")

                await channel.send(embed=embed)

                cursor.execute(
                    'INSERT OR REPLACE INTO welcome_tracker (guild_id, welcome_sent) VALUES (?, ?)',
                    (guild.id, True)
                )
                self.db_connection.commit()
                print(f"✅ Welcome message sent to {guild.name}")

        except Exception as e:
            print(f"❌ Error sending welcome message: {e}")

    async def find_welcome_channel(self, guild):
        """Find the best channel for welcome message"""
        if guild.system_channel and guild.system_channel.permissions_for(guild.me).send_messages:
            return guild.system_channel

        preferred_names = ["general", "welcome", "chat", "lobby"]
        for channel in guild.text_channels:
            if (channel.permissions_for(guild.me).send_messages and
                    any(name in channel.name.lower() for name in preferred_names)):
                return channel

        for channel in guild.text_channels:
            if channel.permissions_for(guild.me).send_messages:
                return channel

        return None


bot = Bot()

if __name__ == "__main__":
    token = os.getenv('DISCORD_TOKEN')
    if not token:
        print("❌ DISCORD_TOKEN not found in environment variables")
        exit(1)

    print("🚀 Starting bot...")
    bot.run(token)