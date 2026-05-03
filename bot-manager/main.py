import os
import asyncio
import disnake
from disnake.ext import commands
from dotenv import load_dotenv
import aiosqlite
import yaml
from pathlib import Path

load_dotenv()


class Bot(commands.Bot):
    def __init__(self):
        intents = disnake.Intents.all()

        command_sync_flags = commands.CommandSyncFlags(
            sync_commands=True,
            sync_commands_debug=False,
            sync_global_commands=True,
            sync_guild_commands=True
        )

        super().__init__(
            command_prefix="!",
            intents=intents,
            help_command=None,
            command_sync_flags=command_sync_flags
        )
        self.db_initialized = False
        self.config = self.load_config()

    def load_config(self):
        """Load configuration from YAML file"""
        config_path = Path("config.yaml")
        if config_path.exists():
            with open(config_path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f) or {}
        else:
            default_config = {
                'bot': {
                    'status': 'online',
                    'activity': 'Managing your server',
                    'activity_type': 'playing'
                },
                'features': {
                    'voice_channels': True,
                    'role_management': True,
                    'ticket_system': True
                },
                'web_dashboard': {
                    'enabled': False,
                    'host': 'localhost',
                    'port': 5000
                }
            }
            with open(config_path, 'w', encoding='utf-8') as f:
                yaml.dump(default_config, f, default_flow_style=False)
            return default_config

    async def on_ready(self):
        print(f'✅ {self.user} is online!')
        print(f'📊 Connected to {len(self.guilds)} servers')

        # Set bot status from config
        activity_type = self.config['bot']['activity_type']
        activity_text = self.config['bot']['activity']

        activity_map = {
            'playing': disnake.ActivityType.playing,
            'listening': disnake.ActivityType.listening,
            'watching': disnake.ActivityType.watching,
            'streaming': disnake.ActivityType.streaming
        }

        activity = disnake.Activity(
            type=activity_map.get(activity_type, disnake.ActivityType.playing),
            name=activity_text
        )

        await self.change_presence(
            status=disnake.Status[self.config['bot']['status']],
            activity=activity
        )

        if not self.db_initialized:
            await self.initialize_database()
            await self.update_database_schema()
            self.db_initialized = True

    async def initialize_database(self):
        """Initialize database with multi-server support"""
        async with aiosqlite.connect('bot_data.db') as conn:
            cursor = await conn.cursor()

            # Guild settings table
            await cursor.execute('''
                CREATE TABLE IF NOT EXISTS guild_settings (
                    guild_id INTEGER PRIMARY KEY,
                    prefix TEXT DEFAULT '!',
                    locale TEXT DEFAULT 'en',
                    welcome_channel_id INTEGER,
                    welcome_message_enabled BOOLEAN DEFAULT TRUE,
                    tickets_channel_id INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Voice creators table
            await cursor.execute('''
                CREATE TABLE IF NOT EXISTS voice_creators (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    creator_channel_id INTEGER,
                    category_id INTEGER,
                    max_channels INTEGER DEFAULT 10,
                    channel_name_template TEXT DEFAULT "🎙️ {user}'s Room",
                    FOREIGN KEY (guild_id) REFERENCES guild_settings (guild_id)
                )
            ''')

            # Active temporary channels
            await cursor.execute('''
                CREATE TABLE IF NOT EXISTS temp_channels (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    owner_id INTEGER,
                    channel_id INTEGER,
                    parent_channel_id INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (guild_id) REFERENCES guild_settings (guild_id)
                )
            ''')

            # Role messages table
            await cursor.execute('''
                CREATE TABLE IF NOT EXISTS role_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    message_id INTEGER,
                    channel_id INTEGER,
                    roles_data TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (guild_id) REFERENCES guild_settings (guild_id)
                )
            ''')

            # Tickets table
            await cursor.execute('''
                CREATE TABLE IF NOT EXISTS tickets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER,
                    user_id INTEGER,
                    channel_id INTEGER,
                    thread_id INTEGER,
                    reason TEXT,
                    status TEXT DEFAULT 'open',
                    claimed_by INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    closed_at TIMESTAMP,
                    FOREIGN KEY (guild_id) REFERENCES guild_settings (guild_id)
                )
            ''')

            # Insert default guild settings for existing guilds
            for guild in self.guilds:
                await cursor.execute('''
                    INSERT OR IGNORE INTO guild_settings (guild_id) VALUES (?)
                ''', (guild.id,))

            await conn.commit()

        print("✅ Database initialized successfully")

    async def update_database_schema(self):
        """Update database schema to latest version"""
        async with aiosqlite.connect('bot_data.db') as conn:
            cursor = await conn.cursor()

            try:
                # Check if channel_id column exists in role_messages table
                await cursor.execute("PRAGMA table_info(role_messages)")
                columns = [column[1] for column in await cursor.fetchall()]

                if 'channel_id' not in columns:
                    print("🔄 Updating database schema: adding channel_id to role_messages")
                    await cursor.execute('ALTER TABLE role_messages ADD COLUMN channel_id INTEGER')

                # Check if tickets_channel_id exists in guild_settings table
                await cursor.execute("PRAGMA table_info(guild_settings)")
                columns = [column[1] for column in await cursor.fetchall()]

                if 'tickets_channel_id' not in columns:
                    print("🔄 Updating database schema: adding tickets_channel_id to guild_settings")
                    await cursor.execute('ALTER TABLE guild_settings ADD COLUMN tickets_channel_id INTEGER')

                # Check if thread_id exists in tickets table
                await cursor.execute("PRAGMA table_info(tickets)")
                columns = [column[1] for column in await cursor.fetchall()]

                if 'thread_id' not in columns:
                    print("🔄 Updating database schema: adding thread_id to tickets")
                    await cursor.execute('ALTER TABLE tickets ADD COLUMN thread_id INTEGER')

                await conn.commit()
                print("✅ Database schema updated successfully")

            except Exception as e:
                print(f"❌ Error updating database schema: {e}")

    async def on_guild_join(self, guild):
        """Send welcome message when bot joins a new server"""
        async with aiosqlite.connect('bot_data.db') as conn:
            cursor = await conn.cursor()
            await cursor.execute('''
                INSERT OR IGNORE INTO guild_settings (guild_id) VALUES (?)
            ''', (guild.id,))
            await conn.commit()

        # Find the best channel to send welcome message
        welcome_channel = None

        # Try system channel first
        if guild.system_channel and guild.system_channel.permissions_for(guild.me).send_messages:
            welcome_channel = guild.system_channel
        else:
            # Try to find a general channel
            for channel in guild.text_channels:
                if channel.permissions_for(guild.me).send_messages:
                    welcome_channel = channel
                    break

        if welcome_channel:
            embed = disnake.Embed(
                title="🤖 Thanks for adding me to your server!",
                description="I'm a multi-purpose Discord bot designed to make server management easier.",
                color=0x00ff00
            )

            embed.add_field(
                name="🚀 Quick Setup (Recommended)",
                value=(
                    "**`/setup_system`** - Automatically creates all necessary channels:\n"
                    "• 🎫 Tickets category and channel\n"
                    "• 🔊 Voice channels category\n"
                    "• 🎤 Voice creator channel\n"
                    "• Configures everything automatically\n\n"
                    "*This is the fastest way to get started!*"
                ),
                inline=False
            )

            embed.add_field(
                name="👑 Manual Setup Commands",
                value=(
                    "**Role Management:**\n"
                    "• `/setup_roles` - Create role selection menus\n\n"
                    "**Voice System:**\n"
                    "• `/setup_voice` - Setup temporary voice channels\n"
                    "• `/remove_voice` - Remove voice system\n\n"
                    "**Ticket System:**\n"
                    "• `/setup_tickets_channel` - Set channel for ticket threads\n"
                    "• `/setup_tickets` - Create ticket panel"
                ),
                inline=False
            )

            embed.add_field(
                name="👥 User Commands (Everyone)",
                value=(
                    "• `/help` - Get help with commands\n"
                    "• `/bot_info` - View bot statistics\n"
                    "• `/role_messages` - List role messages\n"
                    "• `/voice_info` - Check voice system status\n"
                    "• `/ticket_stats` - View ticket statistics"
                ),
                inline=False
            )

            embed.add_field(
                name="⚡ Automatic Features",
                value=(
                    "• **Role Selection**: Click dropdowns in configured messages\n"
                    "• **Voice Channels**: Join creator channel to get personal channel\n"
                    "• **Tickets**: Click 'Create Ticket' button and fill form\n"
                    "• **Thread-based Tickets**: All tickets in organized threads\n"
                    "• All users can use these without commands!"
                ),
                inline=False
            )

            embed.set_footer(text="Use /help for detailed command information • Start with /setup_system")

            try:
                await welcome_channel.send(embed=embed)
                print(f"✅ Sent welcome message to {guild.name}")
            except Exception as e:
                print(f"❌ Could not send welcome message to {guild.name}: {e}")


bot = Bot()


@bot.event
async def on_connect():
    cogs = ['cogs.roles', 'cogs.voice', 'cogs.tickets']

    for cog in cogs:
        try:
            bot.load_extension(cog)
            print(f'✅ Loaded cog: {cog}')
        except Exception as e:
            print(f'❌ Failed to load cog {cog}: {e}')


@bot.slash_command(description="Get help with bot commands and features")
async def help(inter: disnake.ApplicationCommandInteraction):
    """Display help information about all bot commands"""

    # Check if command is used in DMs or guild
    if inter.guild is None:
        # In DMs - show limited commands and note about permissions
        embed = disnake.Embed(
            title="🤖 Bot Help & Commands",
            description="Here are the commands available in DMs. Some commands are only available in servers.",
            color=0x0099ff
        )

        embed.add_field(
            name="👥 Available Commands",
            value=(
                "**`/help`** - Show this help message\n"
                "**`/bot_info`** - View bot statistics and status\n\n"
                "*Note: Role, voice, and ticket commands are only available in servers.*"
            ),
            inline=False
        )

        await inter.response.send_message(embed=embed, ephemeral=True, delete_after=60.0)
        return

    # Original guild-based help code continues here...
    has_manage_roles = inter.author.guild_permissions.manage_roles
    has_manage_channels = inter.author.guild_permissions.manage_channels
    is_admin = inter.author.guild_permissions.administrator

    embed = disnake.Embed(
        title="🤖 Bot Help & Commands",
        description="Here's a complete list of all available commands.",
        color=0x0099ff
    )

    # Quick Setup Command (Admin only)
    if is_admin:
        embed.add_field(
            name="🚀 Quick Setup (Admin Only)",
            value=(
                "**`/setup_system`** - Automatic system setup\n"
                "• Creates tickets category and channel\n"
                "• Creates voice channels category\n"
                "• Creates voice creator channel\n"
                "• Configures everything automatically\n"
                "*Fastest way to get started!*"
            ),
            inline=False
        )

    # User Commands (available to everyone)
    embed.add_field(
        name="👥 User Commands (Everyone)",
        value=(
            "**`/help`** - Show this help message\n"
            "**`/bot_info`** - View bot statistics and status\n"
            "**`/role_messages`** - List all role selection messages on this server\n"
            "**`/voice_info`** - Check voice system status\n"
            "**`/ticket_stats`** - View ticket statistics\n\n"
            "*All users can also use role dropdowns, voice channels, and ticket buttons*"
        ),
        inline=False
    )

    # Admin Commands (require specific permissions)
    admin_commands = ""

    # Role management commands
    if has_manage_roles or is_admin:
        admin_commands += (
            "**`/setup_roles`** - Create role selection message\n"
            "**📝 How to use:**\n"
            "• `message`: The text to display above roles\n"
            "• `roles`: Comma-separated list of role names\n"
            "• `channel`: Channel to send message (optional)\n\n"
            "**⚡ Quick example:**\n"
            "`/setup_roles message:\"Choose your roles:\" roles:\"Gamer, Artist, Programmer\"`\n\n"
            "**💡 Important:**\n"
            "• Roles must exist on server before using this command\n"
            "• Use exact role names (case-sensitive)\n"
            "• Bot role must be higher than roles it manages\n\n"
        )
    else:
        admin_commands += "**`/setup_roles`** - ❌ Requires **Manage Roles** permission\n\n"

    # Voice channel commands
    if has_manage_channels or is_admin:
        admin_commands += (
            "**`/setup_voice`** - Setup temporary voice channels\n"
            "• `creator_channel`: Voice channel that creates temp channels\n"
            "• `category`: Category for temp channels (optional)\n"
            "• `max_channels`: Maximum channels (1-50)\n"
            "• `channel_name`: Name template\n\n"
            "**`/remove_voice`** - Remove voice system configuration\n\n"
        )
    else:
        admin_commands += (
            "**`/setup_voice`** - ❌ Requires **Manage Channels** permission\n"
            "**`/remove_voice`** - ❌ Requires **Manage Channels** permission\n\n"
        )

    # Ticket commands
    if has_manage_channels or is_admin:
        admin_commands += (
            "**`/setup_tickets_channel`** - Set channel for ticket threads\n"
            "• `channel`: Channel where ticket threads will be created\n\n"
            "**`/setup_tickets`** - Create ticket creation panel\n"
            "• `channel`: Channel for ticket panel (optional)\n"
        )
    else:
        admin_commands += (
            "**`/setup_tickets_channel`** - ❌ Requires **Manage Channels** permission\n"
            "**`/setup_tickets`** - ❌ Requires **Manage Channels** permission\n"
        )

    if admin_commands:
        embed.add_field(
            name="👑 Administrator Commands",
            value=admin_commands,
            inline=False
        )

    # Permission information
    permissions_info = []
    if is_admin:
        permissions_info.append("✅ You have **Administrator** permission")
        permissions_info.append("✅ You can use **all commands**")
    else:
        if has_manage_roles:
            permissions_info.append("✅ You have **Manage Roles** permission")
        else:
            permissions_info.append("❌ You need **Manage Roles** for role setup")

        if has_manage_channels:
            permissions_info.append("✅ You have **Manage Channels** permission")
        else:
            permissions_info.append("❌ You need **Manage Channels** for voice/ticket setup")

    embed.add_field(
        name="🔐 Your Permissions",
        value="\n".join(permissions_info),
        inline=False
    )

    # Detailed role commands explanation
    if has_manage_roles or is_admin:
        embed.add_field(
            name="🎭 Role System Details",
            value=(
                "**For `/setup_roles`:**\n"
                "1. **Create roles first** in server settings\n"
                "2. **Use exact role names** (copy from server settings)\n"
                "3. **Example command:** `/setup_roles message:\"Select roles:\" roles:\"Gamer, Artist\" channel:#roles`\n"
                "4. **Bot requirements:** Manage Roles permission + higher role position\n\n"

                "**For `/role_messages`:**\n"
                "• Shows all active role selection messages\n"
                "• Provides direct links to each message\n"
                "• Useful for management and cleanup\n"
                "• Available to all server members"
            ),
            inline=False
        )

    # Automatic features for users
    embed.add_field(
        name="⚡ Features for All Users",
        value=(
            "**Role Selection** - Use dropdown menus in configured messages\n"
            "**Voice Channels** - Join the creator channel to get your own temporary channel\n"
            "**Ticket System** - Click 'Create Ticket' button and fill out the form\n"
            "**Thread-based Tickets** - All tickets organized in threads (no channel spam)\n"
            "**No commands needed!** - These features work through buttons and dropdowns"
        ),
        inline=False
    )

    embed.set_footer(text="Need more help? Contact server administrators")

    await inter.response.send_message(embed=embed, ephemeral=True, delete_after=60.0)


@bot.slash_command(description="Check bot status and information")
async def bot_info(inter: disnake.ApplicationCommandInteraction):
    """Get bot information and statistics"""

    embed = disnake.Embed(
        title="🤖 Bot Information",
        color=0x00ff00
    )

    embed.add_field(name="Servers", value=str(len(bot.guilds)), inline=True)
    embed.add_field(name="Ping", value=f"{round(bot.latency * 1000)}ms", inline=True)
    embed.add_field(name="Uptime", value="Online", inline=True)

    # Database stats
    async with aiosqlite.connect('bot_data.db') as conn:
        cursor = await conn.cursor()

        await cursor.execute('SELECT COUNT(*) FROM guild_settings')
        guild_count = (await cursor.fetchone())[0]

        await cursor.execute('SELECT COUNT(*) FROM tickets WHERE status = "open"')
        open_tickets = (await cursor.fetchone())[0]

        await cursor.execute('SELECT COUNT(*) FROM temp_channels')
        temp_channels = (await cursor.fetchone())[0]

    embed.add_field(name="Configured Servers", value=str(guild_count), inline=True)
    embed.add_field(name="Open Tickets", value=str(open_tickets), inline=True)
    embed.add_field(name="Active Voice Channels", value=str(temp_channels), inline=True)

    # Features status
    features_status = []
    if bot.config['features']['role_management']:
        features_status.append("✅ Role Management")
    if bot.config['features']['voice_channels']:
        features_status.append("✅ Voice Channels")
    if bot.config['features']['ticket_system']:
        features_status.append("✅ Ticket System")

    embed.add_field(
        name="Active Features",
        value="\n".join(features_status),
        inline=False
    )

    embed.set_footer(text=f"Bot ID: {bot.user.id} | Use /help for commands")

    await inter.response.send_message(embed=embed, delete_after=60.0)


if __name__ == "__main__":
    token = os.getenv('DISCORD_BOT_TOKEN')
    if not token:
        print("❌ DISCORD_BOT_TOKEN not found in .env file")
    else:
        print("🚀 Starting bot...")
        bot.run(token)