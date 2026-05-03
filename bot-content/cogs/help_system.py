import disnake
from disnake.ext import commands

class HelpSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.slash_command(
        name="help",
        description="Show all available commands for content management"
    )
    async def help_command(
            self,
            inter: disnake.ApplicationCommandInteraction,
            category: str = commands.Param(
                default=None,
                choices=["embeds", "commands", "notifier", "info", "all"]
            )
    ):
        embed = disnake.Embed(
            title="🤖 Content Management Bot Help",
            description="Manage your server content with these powerful commands",
            color=0x3498db
        )

        if category is None or category == "all":
            self.add_embeds_help(embed)
            self.add_commands_help(embed)
            self.add_notifier_help(embed)
            self.add_info_help(embed)
            self.add_general_help(embed)

        elif category == "embeds":
            self.add_embeds_help(embed)

        elif category == "commands":
            self.add_commands_help(embed)

        elif category == "notifier":
            self.add_notifier_help(embed)

        elif category == "info":
            self.add_info_help(embed)

        embed.set_footer(text="Use /help [category] for specific category help")
        await inter.response.send_message(embed=embed, ephemeral=True)

    def add_embeds_help(self, embed):
        embed.add_field(
            name="🎨 Embed Content Creation",
            value=(
                "`/create_embed` - Create beautiful content messages\n"
                "• `channel` - Where to display your content\n"
                "• `title` - Content title\n"
                "• `description` - Main content text\n"
                "• `color` - Brand color (optional, default: #3498db)\n"
                "• `thumbnail_url` - Content thumbnail (optional)\n"
                "• `image_url` - Main content image (optional)\n\n"
                "**Perfect for:** Announcements, guides, news, featured content"
            ),
            inline=False
        )

    def add_commands_help(self, embed):
        embed.add_field(
            name="⚙️ Custom Content Commands",
            value=(
                "`/add_command` - Create custom content commands\n"
                "`/command` - Execute custom commands\n"
                "`/list_commands` - Show all custom commands\n"
                "`/delete_command` - Remove custom commands\n\n"
                "**Content Variables:**\n"
                "• `{user}` - Mention the user\n"
                "• `{guild}` - Server name\n"
                "• `{channel}` - Current channel mention\n"
                "• `{member_count}` - Server member count\n\n"
                "**Use cases:** Quick replies, FAQs, server information"
            ),
            inline=False
        )

    def add_notifier_help(self, embed):
        embed.add_field(
            name="📢 Twitch Notifications",
            value=(
                "`/add_notifier` - Track Twitch streamers\n"
                "`/list_notifiers` - Show active stream trackers\n"
                "`/clear_notifiers` - Remove all stream trackers\n\n"
                "**Parameters:**\n"
                "• `channel` - Notification delivery channel\n"
                "• `source_url` - Twitch channel URL\n"
                "• `platform` - twitch\n\n"
                "**Features:**\n"
                "• Live stream notifications\n"
                "• Automatic checks every 10 minutes\n"
                "• Stream details (viewers, game, status)"
            ),
            inline=False
        )

    def add_info_help(self, embed):
        embed.add_field(
            name="ℹ️ Bot Information",
            value=(
                "`/status` - Check bot status and connection\n\n"
                "**Status Information:**\n"
                "• Current connection ping\n"
                "• Online/offline status\n"
                "• Basic bot functionality overview"
            ),
            inline=False
        )

    def add_general_help(self, embed):
        embed.add_field(
            name="ℹ️ About This Bot",
            value=(
                "**Content Management Focus:**\n"
                "• Create engaging embed content\n"
                "• Automate content delivery\n"
                "• Track Twitch streamers\n"
                "• Custom command system\n\n"
                "**Primary Function:** Server content management and creation"
            ),
            inline=False
        )

def setup(bot):
    bot.add_cog(HelpSystem(bot))