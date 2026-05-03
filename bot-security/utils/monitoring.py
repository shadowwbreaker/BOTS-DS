import psutil
import asyncio
from datetime import datetime
from typing import Dict, Any
import disnake
from disnake.ext import tasks

class Monitoring:
    """
    Bot and server performance monitoring system.
    """

    def __init__(self, bot):
        self.bot = bot
        self.performance_stats = {
            "start_time": datetime.utcnow(),
            "commands_processed": 0,
            "messages_processed": 0,
            "events_processed": 0
        }

    @tasks.loop(seconds=60)
    async def system_monitoring(self):
        """System resource monitoring"""
        try:
            cpu_percent = psutil.cpu_percent()
            memory = psutil.virtual_memory()
            disk = psutil.disk_usage('/')

            stats = {
                "cpu_percent": cpu_percent,
                "memory_percent": memory.percent,
                "memory_used_gb": memory.used / (1024 ** 3),
                "memory_total_gb": memory.total / (1024 ** 3),
                "disk_used_gb": disk.used / (1024 ** 3),
                "disk_total_gb": disk.total / (1024 ** 3),
                "timestamp": datetime.utcnow()
            }

            # Log statistics
            await self._log_system_stats(stats)

            # Check critical values
            if cpu_percent > 80 or memory.percent > 80:
                await self._alert_high_usage(stats)

        except Exception as e:
            print(f"Monitoring error: {e}")

    async def _log_system_stats(self, stats: Dict[str, Any]):
        """Log system statistics"""
        for guild in self.bot.guilds:
            try:
                settings = await self.bot.db.get_guild_settings(guild.id)
                if settings and settings[0]:  # log_channel_id
                    log_channel = guild.get_channel(settings[0])
                    if log_channel and log_channel.permissions_for(guild.me).send_messages:

                        # Send once per hour or at high values
                        if stats["cpu_percent"] > 70 or stats["memory_percent"] > 70:
                            embed = disnake.Embed(
                                title="📊 System Monitoring",
                                color=disnake.Color.orange(),
                                timestamp=stats["timestamp"]
                            )

                            embed.add_field(
                                name="CPU",
                                value=f"{stats['cpu_percent']}%",
                                inline=True
                            )
                            embed.add_field(
                                name="Memory",
                                value=f"{stats['memory_percent']}%",
                                inline=True
                            )
                            embed.add_field(
                                name="Disk",
                                value=f"{stats['disk_used_gb']:.1f}/{stats['disk_total_gb']:.1f} GB",
                                inline=True
                            )

                            await log_channel.send(embed=embed)

            except Exception as e:
                continue  # Skip errors in individual servers

    async def _alert_high_usage(self, stats: Dict[str, Any]):
        """High usage alert"""
        message = (
            f"🚨 HIGH SYSTEM LOAD:\n"
            f"CPU: {stats['cpu_percent']}%\n"
            f"Memory: {stats['memory_percent']}%\n"
            f"Time: {stats['timestamp'].strftime('%Y-%m-%d %H:%M:%S')}"
        )

        # Can add sending to bot owner
        print(f"ALERT: {message}")

    def increment_counter(self, counter_name: str):
        """Increment event counter"""
        if counter_name in self.performance_stats:
            self.performance_stats[counter_name] += 1

    def get_bot_stats(self) -> Dict[str, Any]:
        """Get bot statistics"""
        uptime = datetime.utcnow() - self.performance_stats["start_time"]

        # FIX: Safe access to bot attributes
        bot_latency = getattr(self.bot, 'latency', 0) * 1000
        guilds_count = len(getattr(self.bot, 'guilds', []))
        users_count = len(getattr(self.bot, 'users', []))

        return {
            "uptime_days": uptime.days,
            "uptime_hours": uptime.seconds // 3600,
            "guilds_count": guilds_count,
            "users_count": users_count,
            "commands_processed": self.performance_stats["commands_processed"],
            "messages_processed": self.performance_stats["messages_processed"],
            "events_processed": self.performance_stats["events_processed"],
            "average_latency": round(bot_latency, 2)
        }

    def start_monitoring(self):
        """Start monitoring"""
        self.system_monitoring.start()

    @tasks.loop(hours=1)
    async def cleanup_old_stats(self):
        """Cleanup old statistics"""
        # Can add cleanup of old database records here
        pass