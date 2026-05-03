import disnake
from disnake.ext import commands
import aiosqlite
from datetime import datetime
import asyncio


class TicketModal(disnake.ui.Modal):
    def __init__(self, guild_id):
        components = [
            disnake.ui.TextInput(
                label="Reason for ticket",
                placeholder="Please describe why you're creating this ticket...",
                custom_id="reason",
                style=disnake.TextInputStyle.paragraph,
                max_length=500,
            ),
            disnake.ui.TextInput(
                label="Additional Information",
                placeholder="Any other relevant information...",
                custom_id="additional_info",
                style=disnake.TextInputStyle.paragraph,
                max_length=1000,
                required=False,
            )
        ]
        super().__init__(title="Create Ticket", components=components, custom_id=f"ticket_modal_{guild_id}")

    async def callback(self, inter: disnake.ModalInteraction):
        await inter.response.defer(ephemeral=True)
        await self.create_ticket_thread(inter)

    async def create_ticket_thread(self, inter: disnake.ModalInteraction):
        """Create a ticket thread in the dedicated tickets channel"""

        reason = inter.text_values["reason"]
        additional_info = inter.text_values.get("additional_info", "None provided")

        # Get the tickets channel from database
        async with aiosqlite.connect('bot_data.db') as conn:
            cursor = await conn.cursor()

            await cursor.execute(
                'SELECT tickets_channel_id FROM guild_settings WHERE guild_id = ?',
                (inter.guild_id,)
            )
            result = await cursor.fetchone()

            if not result or not result[0]:
                await inter.edit_original_response(
                    "❌ Tickets channel is not configured. Please contact administrator.",
                    delete_after=30.0
                )
                return

            tickets_channel_id = result[0]
            tickets_channel = inter.guild.get_channel(tickets_channel_id)

            if not tickets_channel:
                await inter.edit_original_response(
                    "❌ Tickets channel not found. Please contact administrator.",
                    delete_after=30.0
                )
                return

            # Get ticket number
            await cursor.execute(
                'SELECT COUNT(*) FROM tickets WHERE guild_id = ?',
                (inter.guild_id,)
            )
            ticket_count = (await cursor.fetchone())[0] + 1

            # Create thread in the tickets channel
            thread_name = f"ticket-{ticket_count:04d}-{inter.author.display_name}"

            try:
                # Create a public thread
                thread = await tickets_channel.create_thread(
                    name=thread_name,
                    type=disnake.ChannelType.public_thread,
                    reason=f"Ticket created by {inter.author.display_name}"
                )

                # Create ticket embed
                embed = disnake.Embed(
                    title=f"Ticket #{ticket_count}",
                    color=0x00ff00,
                    timestamp=datetime.utcnow()
                )
                embed.add_field(name="User", value=f"{inter.author.mention} ({inter.author.id})", inline=True)
                embed.add_field(name="Created", value=f"<t:{int(datetime.utcnow().timestamp())}:R>", inline=True)
                embed.add_field(name="Reason", value=reason, inline=False)

                if additional_info != "None provided":
                    embed.add_field(name="Additional Info", value=additional_info, inline=False)

                embed.set_footer(text=f"Ticket ID: {ticket_count}")

                # Create action buttons
                view = disnake.ui.View()
                view.add_item(disnake.ui.Button(
                    style=disnake.ButtonStyle.danger,
                    label="Close Ticket",
                    custom_id=f"close_ticket_{inter.guild_id}"
                ))
                view.add_item(disnake.ui.Button(
                    style=disnake.ButtonStyle.secondary,
                    label="Claim Ticket",
                    custom_id=f"claim_ticket_{inter.guild_id}"
                ))

                # Find staff roles and mention them
                staff_roles = [
                    disnake.utils.get(inter.guild.roles, name="Admin"),
                    disnake.utils.get(inter.guild.roles, name="Moderator"),
                    disnake.utils.get(inter.guild.roles, name="Staff")
                ]
                staff_mentions = " ".join([role.mention for role in staff_roles if role])

                # Send initial message to the thread
                await thread.send(
                    content=f"{inter.author.mention} {staff_mentions}",
                    embed=embed,
                    view=view
                )

                # Store ticket in database with thread_id
                await cursor.execute('''
                    INSERT INTO tickets (guild_id, user_id, channel_id, reason, status, thread_id)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (inter.guild_id, inter.author.id, tickets_channel_id, reason, 'open', thread.id))
                await conn.commit()

                # Delete the original button message and send confirmation
                try:
                    await inter.message.delete()
                except:
                    pass

                await inter.edit_original_response(
                    f"✅ Ticket created! {thread.mention}",
                    delete_after=30.0
                )

            except Exception as e:
                await inter.edit_original_response(
                    f"❌ Error creating ticket: {e}",
                    delete_after=30.0
                )


class TicketSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db_lock = asyncio.Lock()

    @commands.slash_command(description="Automatically create tickets channel and voice creator channel")
    @commands.has_permissions(administrator=True)
    async def setup_system(self, inter: disnake.ApplicationCommandInteraction):
        """Automatically create all necessary channels for the system"""

        # Create tickets category
        tickets_category = await inter.guild.create_category_channel(
            name="🎫 Tickets System",
            position=0
        )

        # Create tickets text channel
        tickets_channel = await inter.guild.create_text_channel(
            name="🎫-tickets",
            category=tickets_category,
            topic="All ticket threads will be created here automatically"
        )

        # Create voice channels category
        voice_category = await inter.guild.create_category_channel(
            name="🔊 Voice Channels",
            position=1
        )

        # Create voice creator channel
        voice_creator = await inter.guild.create_voice_channel(
            name="🎤 Create Voice Channel",
            category=voice_category,
            user_limit=1
        )

        # Save tickets channel to database
        async with self.db_lock:
            async with aiosqlite.connect('bot_data.db') as conn:
                cursor = await conn.cursor()

                await cursor.execute('''
                    INSERT OR REPLACE INTO guild_settings (guild_id, tickets_channel_id)
                    VALUES (?, ?)
                ''', (inter.guild_id, tickets_channel.id))

                # Save voice creator to database
                await cursor.execute('''
                    INSERT OR REPLACE INTO voice_creators 
                    (guild_id, creator_channel_id, category_id, max_channels, channel_name_template)
                    VALUES (?, ?, ?, ?, ?)
                ''', (inter.guild_id, voice_creator.id, voice_category.id, 10, "🎙️ {user}'s Room"))

                await conn.commit()

        # Create embed with results
        embed = disnake.Embed(
            title="✅ System Setup Complete",
            description="All necessary channels have been created automatically!",
            color=0x00ff00,
            timestamp=datetime.utcnow()
        )

        embed.add_field(
            name="Created Channels",
            value=(
                f"• {tickets_category.mention} - Tickets category\n"
                f"• {tickets_channel.mention} - Tickets channel\n"
                f"• {voice_category.mention} - Voice channels category\n"
                f"• {voice_creator.mention} - Voice creator channel"
            ),
            inline=False
        )

        embed.add_field(
            name="Next Steps",
            value=(
                "1. Use `/setup_tickets` to create ticket panel\n"
                "2. Users can join voice creator to get personal channel\n"
                "3. All tickets will appear as threads in tickets channel"
            ),
            inline=False
        )

        embed.set_footer(text="System automatically configured")

        await inter.response.send_message(embed=embed, delete_after=60.0)

    @commands.slash_command(description="Setup the tickets channel for all tickets")
    @commands.has_permissions(manage_channels=True)
    async def setup_tickets_channel(
            self,
            inter: disnake.ApplicationCommandInteraction,
            channel: disnake.TextChannel = None
    ):
        """Set the channel where all ticket threads will be created"""

        if not channel:
            await inter.response.send_message(
                "❌ Please specify a channel. Usage: `/setup_tickets_channel #channel`",
                ephemeral=True,
                delete_after=30.0
            )
            return

        async with self.db_lock:
            async with aiosqlite.connect('bot_data.db') as conn:
                cursor = await conn.cursor()

                # Update guild settings with tickets channel
                await cursor.execute('''
                    INSERT OR REPLACE INTO guild_settings (guild_id, tickets_channel_id)
                    VALUES (?, ?)
                ''', (inter.guild_id, channel.id))

                await conn.commit()

        embed = disnake.Embed(
            title="🎫 Tickets Channel Configured",
            description=f"All new tickets will be created as threads in {channel.mention}",
            color=0x00ff00
        )
        embed.add_field(
            name="How it works",
            value="• Users click 'Create Ticket' button\n• They fill out the form\n• A new thread is created in this channel\n• Staff can manage all tickets in one place",
            inline=False
        )

        await inter.response.send_message(embed=embed, delete_after=30.0)

    @commands.slash_command(description="Setup ticket creation panel")
    @commands.has_permissions(manage_channels=True)
    async def setup_tickets(
            self,
            inter: disnake.ApplicationCommandInteraction,
            channel: disnake.TextChannel = None
    ):
        """Setup the ticket creation panel"""

        if not channel:
            channel = inter.channel

        embed = disnake.Embed(
            title="🎫 Support Tickets",
            description="Need help? Create a ticket by clicking the button below!",
            color=0x0099ff
        )
        embed.add_field(
            name="How it works",
            value="1. Click the 'Create Ticket' button\n2. Fill out the form\n3. We'll help you in a private thread",
            inline=False
        )
        embed.set_footer(text="Our support team will respond as soon as possible")

        view = disnake.ui.View(timeout=None)
        view.add_item(disnake.ui.Button(
            style=disnake.ButtonStyle.primary,
            label="Create Ticket",
            custom_id=f"create_ticket_{inter.guild_id}"
        ))

        await inter.response.send_message("✅ Ticket panel created!", ephemeral=True, delete_after=30.0)
        await channel.send(embed=embed, view=view)

    @commands.Cog.listener()
    async def on_button_click(self, inter: disnake.MessageInteraction):
        """Handle ticket button clicks"""

        if inter.component.custom_id.startswith("create_ticket_"):
            guild_id = int(inter.component.custom_id.split("_")[2])
            if guild_id == inter.guild_id:
                # Check if tickets channel is configured
                async with aiosqlite.connect('bot_data.db') as conn:
                    cursor = await conn.cursor()
                    await cursor.execute(
                        'SELECT tickets_channel_id FROM guild_settings WHERE guild_id = ?',
                        (inter.guild_id,)
                    )
                    result = await cursor.fetchone()

                if not result or not result[0]:
                    await inter.response.send_message(
                        "❌ Tickets system is not configured. Please contact administrator.",
                        ephemeral=True,
                        delete_after=30.0
                    )
                    return

                modal = TicketModal(inter.guild_id)
                await inter.response.send_modal(modal)

        elif inter.component.custom_id.startswith("close_ticket_"):
            guild_id = int(inter.component.custom_id.split("_")[2])
            if guild_id == inter.guild_id:
                await self.close_ticket(inter)

        elif inter.component.custom_id.startswith("claim_ticket_"):
            guild_id = int(inter.component.custom_id.split("_")[2])
            if guild_id == inter.guild_id:
                await self.claim_ticket(inter)

    async def close_ticket(self, inter: disnake.MessageInteraction):
        """Close ticket thread"""
        try:
            # Update database
            async with self.db_lock:
                async with aiosqlite.connect('bot_data.db') as conn:
                    cursor = await conn.cursor()
                    await cursor.execute(
                        'UPDATE tickets SET status = ?, closed_at = CURRENT_TIMESTAMP WHERE thread_id = ?',
                        ('closed', inter.channel.id)
                    )
                    await conn.commit()

            # Create simple transcript
            messages = []
            async for message in inter.channel.history(limit=100):
                messages.append(f"{message.author.display_name}: {message.content}")

            transcript = "\n".join(reversed(messages))

            # Send to log channel (if exists)
            log_channel = disnake.utils.get(inter.guild.text_channels, name="ticket-logs")
            if log_channel and len(transcript) < 1900:
                embed = disnake.Embed(
                    title=f"Ticket Closed - #{inter.channel.name}",
                    description=f"Closed by: {inter.author.mention}",
                    color=0xff0000
                )
                embed.add_field(name="Transcript", value=f"```{transcript}```", inline=False)
                await log_channel.send(embed=embed)

            await inter.response.send_message("🗑️ Archiving this ticket thread...", delete_after=5.0)
            await asyncio.sleep(3)

            # Archive the thread instead of deleting it
            try:
                if isinstance(inter.channel, disnake.Thread):
                    await inter.channel.edit(archived=True, locked=True)
            except Exception as e:
                print(f"Error archiving thread: {e}")

        except Exception as e:
            await inter.response.send_message(
                f"❌ Error closing ticket: {e}",
                ephemeral=True,
                delete_after=30.0
            )

    async def claim_ticket(self, inter: disnake.MessageInteraction):
        """Claim ticket for handling"""
        try:
            # Update thread name
            new_name = f"claimed-{inter.channel.name}"
            if isinstance(inter.channel, disnake.Thread):
                await inter.channel.edit(name=new_name)

            # Update database
            async with self.db_lock:
                async with aiosqlite.connect('bot_data.db') as conn:
                    cursor = await conn.cursor()
                    await cursor.execute(
                        'UPDATE tickets SET claimed_by = ? WHERE thread_id = ?',
                        (inter.author.id, inter.channel.id)
                    )
                    await conn.commit()

            # Add claim notice
            embed = disnake.Embed(
                title="✅ Ticket Claimed",
                description=f"This ticket has been claimed by {inter.author.mention}",
                color=0x00ff00
            )

            await inter.response.send_message(embed=embed, delete_after=30.0)

        except Exception as e:
            await inter.response.send_message(
                f"❌ Error claiming ticket: {e}",
                ephemeral=True,
                delete_after=30.0
            )

    @commands.slash_command(description="Get ticket statistics")
    async def ticket_stats(self, inter: disnake.ApplicationCommandInteraction):
        """Get ticket statistics"""

        try:
            async with aiosqlite.connect('bot_data.db') as conn:
                cursor = await conn.cursor()

                await cursor.execute('''
                    SELECT status, COUNT(*) FROM tickets 
                    WHERE guild_id = ? GROUP BY status
                ''', (inter.guild_id,))

                stats = await cursor.fetchall()

            embed = disnake.Embed(title="📊 Ticket Statistics", color=0x0099ff)

            for status, count in stats:
                embed.add_field(name=status.title(), value=str(count), inline=True)

            await inter.response.send_message(embed=embed, delete_after=60.0)

        except Exception as e:
            await inter.response.send_message(
                f"❌ Error getting ticket stats: {e}",
                ephemeral=True,
                delete_after=30.0
            )


def setup(bot):
    bot.add_cog(TicketSystem(bot))