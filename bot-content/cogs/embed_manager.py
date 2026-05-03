import disnake
from disnake.ui import Button, View, TextInput, Modal
from disnake.ext import commands


class MoreInfoModal(Modal):
    def __init__(self, message_id: str, bot):
        self.message_id = message_id
        self.bot = bot
        components = [
            TextInput(
                label="More Info Text",
                placeholder="Enter additional information here...",
                custom_id="more_info_text",
                style=disnake.TextInputStyle.paragraph,
                max_length=2000,
                required=True
            )
        ]
        super().__init__(title="More Information", components=components, custom_id="more_info_modal")

    async def callback(self, inter: disnake.ModalInteraction):
        more_info_text = inter.text_values["more_info_text"]

        # Сохраняем текст в базу данных
        cursor = self.bot.db_connection.cursor()
        try:
            cursor.execute(
                'INSERT OR REPLACE INTO embed_buttons (message_id, guild_id, channel_id, more_info_text) VALUES (?, ?, ?, ?)',
                (self.message_id, inter.guild.id, inter.channel.id, more_info_text)
            )
            self.bot.db_connection.commit()
        except Exception as e:
            await inter.response.send_message(
                f"❌ Error saving information: {e}",
                ephemeral=True
            )
            return

        embed = disnake.Embed(
            title="📋 Additional Information",
            description=more_info_text,
            color=0x3498db,
            timestamp=disnake.utils.utcnow()
        )
        embed.set_footer(text=f"Requested by {inter.author.display_name}")

        await inter.response.send_message(embed=embed, ephemeral=True)


class EditMoreInfoModal(Modal):
    def __init__(self, message_id: str, bot, current_text: str = ""):
        self.message_id = message_id
        self.bot = bot
        components = [
            TextInput(
                label="More Info Text",
                placeholder="Enter additional information here...",
                custom_id="more_info_text",
                style=disnake.TextInputStyle.paragraph,
                max_length=2000,
                value=current_text,
                required=True
            )
        ]
        super().__init__(title="Edit More Information", components=components, custom_id="edit_more_info_modal")

    async def callback(self, inter: disnake.ModalInteraction):
        more_info_text = inter.text_values["more_info_text"]

        # Обновляем текст в базе данных
        cursor = self.bot.db_connection.cursor()
        try:
            cursor.execute(
                'UPDATE embed_buttons SET more_info_text = ? WHERE message_id = ?',
                (more_info_text, self.message_id)
            )
            self.bot.db_connection.commit()
        except Exception as e:
            await inter.response.send_message(
                f"❌ Error updating information: {e}",
                ephemeral=True
            )
            return

        embed = disnake.Embed(
            title="✅ Information Updated",
            description="The additional information has been successfully updated!",
            color=0x00ff00,
            timestamp=disnake.utils.utcnow()
        )

        await inter.response.send_message(embed=embed, ephemeral=True)


class EmbedManager(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.slash_command(
        name="create_embed",
        description="Create beautiful embed messages"
    )
    @commands.has_permissions(manage_messages=True)
    async def create_embed(
            self,
            inter: disnake.ApplicationCommandInteraction,
            channel: disnake.TextChannel,
            title: str,
            description: str,
            color: str = "#3498db",
            thumbnail_url: str = None,
            image_url: str = None,
            more_info_text: str = None
    ):
        try:
            if color.startswith('#'):
                color = int(color[1:], 16)
            else:
                color = int(color, 16)
        except ValueError:
            color = 0x3498db

        embed = disnake.Embed(
            title=title[:256],
            description=description[:4096],
            color=color
        )

        if thumbnail_url:
            embed.set_thumbnail(url=thumbnail_url)

        if image_url:
            embed.set_image(url=image_url)

        embed.set_footer(text=f"Created by {inter.author.display_name}")
        embed.timestamp = disnake.utils.utcnow()

        view = View()

        # Всегда добавляем кнопку "More Info"
        view.add_item(Button(
            label="More Info",
            style=disnake.ButtonStyle.primary,
            custom_id=f"embed_details_{inter.id}"  # Уникальный ID для этой кнопки
        ))

        try:
            message = await channel.send(embed=embed, view=view)

            # Если текст предоставлен в команде, сохраняем его в базу данных
            if more_info_text:
                cursor = self.bot.db_connection.cursor()
                try:
                    cursor.execute(
                        'INSERT OR REPLACE INTO embed_buttons (message_id, guild_id, channel_id, more_info_text) VALUES (?, ?, ?, ?)',
                        (str(message.id), inter.guild.id, channel.id, more_info_text)
                    )
                    self.bot.db_connection.commit()
                    print(f"✅ More info text saved for message {message.id}")
                except Exception as e:
                    print(f"❌ Error saving more info text: {e}")

            await inter.response.send_message(
                f"✅ Embed successfully sent to {channel.mention}",
                ephemeral=True
            )
        except disnake.Forbidden:
            await inter.response.send_message(
                "❌ I don't have permission to send messages in that channel.",
                ephemeral=True
            )

    @commands.slash_command(
        name="edit_more_info",
        description="Edit the 'More Info' text for an embed message"
    )
    @commands.has_permissions(manage_messages=True)
    async def edit_more_info(
            self,
            inter: disnake.ApplicationCommandInteraction,
            message_url: str
    ):
        """Edit the more info text for an existing embed message"""
        # Извлекаем ID сообщения из URL
        try:
            # Формат URL: https://discord.com/channels/GUILD_ID/CHANNEL_ID/MESSAGE_ID
            parts = message_url.split('/')
            message_id = parts[-1]
            channel_id = parts[-2]

            # Получаем текущий текст из базы данных
            cursor = self.bot.db_connection.cursor()
            cursor.execute(
                'SELECT more_info_text FROM embed_buttons WHERE message_id = ?',
                (message_id,)
            )
            result = cursor.fetchone()
            current_text = result[0] if result else ""

            await inter.response.send_modal(EditMoreInfoModal(message_id, self.bot, current_text))

        except Exception as e:
            await inter.response.send_message(
                f"❌ Error parsing message URL: {e}\nPlease provide a valid message URL.",
                ephemeral=True
            )

    @commands.Cog.listener()
    async def on_button_click(self, inter: disnake.MessageInteraction):
        if inter.component.custom_id.startswith("embed_details_"):
            # Ищем текст в базе данных по ID сообщения
            cursor = self.bot.db_connection.cursor()
            cursor.execute(
                'SELECT more_info_text FROM embed_buttons WHERE message_id = ?',
                (str(inter.message.id),)
            )
            result = cursor.fetchone()

            if result and result[0]:
                # Текст найден в базе данных - показываем его
                more_info_text = result[0]
                embed = disnake.Embed(
                    title="📋 Additional Information",
                    description=more_info_text,
                    color=0x3498db,
                    timestamp=disnake.utils.utcnow()
                )
                embed.set_footer(text=f"Requested by {inter.author.display_name}")
                await inter.response.send_message(embed=embed, ephemeral=True)
            else:
                # Текст не найден - предлагаем ввести его
                await inter.response.send_modal(MoreInfoModal(str(inter.message.id), self.bot))


def setup(bot):
    bot.add_cog(EmbedManager(bot))