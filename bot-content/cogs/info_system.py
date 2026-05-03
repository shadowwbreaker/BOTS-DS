import disnake
from disnake.ext import commands

class InfoSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.slash_command(
        name="status",
        description="Check bot status and ping"
    )
    async def status_command(self, inter: disnake.ApplicationCommandInteraction):
        embed = disnake.Embed(
            title="🤖 Bot Status",
            color=0x3498db
        )

        embed.add_field(
            name="Connection Status",
            value=f"**Ping:** {round(self.bot.latency * 1000)}ms\n**Status:** Online ✅",
            inline=False
        )

        embed.add_field(
            name="Bot Information",
            value=(
                "I'm a content management bot that helps with:\n"
                "• Creating beautiful embed messages\n"
                "• Managing custom commands\n"
                "• Tracking YouTube/Twitch content\n"
                "• Organizing server content"
            ),
            inline=False
        )

        await inter.response.send_message(embed=embed, ephemeral=True)

def setup(bot):
    bot.add_cog(InfoSystem(bot))