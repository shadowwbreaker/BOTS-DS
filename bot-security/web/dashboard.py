# ./web/dashboard.py
from flask import Flask, render_template, jsonify, request
import threading
import sqlite3
import os
from datetime import datetime, timedelta
import json


class WebDashboard:
    """
    Веб-панель управления для мониторинга бота.
    """

    def __init__(self, bot=None):
        self.bot = bot
        self.app = Flask(__name__,
                         template_folder='templates',
                         static_folder='static')
        self.setup_routes()
        self.db_path = "data/bot_data.db"

    def setup_routes(self):
        """Настройка маршрутов Flask"""

        @self.app.route('/')
        def dashboard():
            """Основная панель управления"""
            stats = self.get_bot_stats()
            return render_template('dashboard.html', stats=stats)

        @self.app.route('/api/stats')
        def api_stats():
            """API для получения статистики"""
            stats = self.get_bot_stats()
            return jsonify(stats)

        @self.app.route('/api/guilds')
        def api_guilds():
            """API для получения списка серверов"""
            guilds = self.get_guilds_list()
            return jsonify(guilds)

        @self.app.route('/api/guild/<int:guild_id>')
        def api_guild_stats(guild_id):
            """API для статистики конкретного сервера"""
            stats = self.get_guild_stats(guild_id)
            return jsonify(stats)

        @self.app.route('/health')
        def health_check():
            """Проверка здоровья сервиса"""
            return jsonify({"status": "healthy", "timestamp": datetime.utcnow().isoformat()})

    def get_bot_stats(self) -> dict:
        """Получение общей статистики бота"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Общая статистика
            cursor.execute("SELECT COUNT(*) FROM guild_settings")
            total_guilds = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*) FROM guild_settings WHERE anti_raid_enabled = 1")
            active_anti_raid = cursor.fetchone()[0]

            # Статистика за последние 24 часа
            since_time = (datetime.utcnow() - timedelta(hours=24)).isoformat()
            cursor.execute(
                "SELECT event_type, COUNT(*) FROM guild_stats WHERE created_at >= ? GROUP BY event_type",
                (since_time,)
            )
            recent_events = dict(cursor.fetchall())

            conn.close()

            # Если бот доступен, добавляем его статистику
            bot_stats = {}
            if self.bot:
                bot_stats = {
                    "latency": round(self.bot.latency * 1000, 2),
                    "guilds_count": len(self.bot.guilds),
                    "users_count": len(self.bot.users),
                    "uptime": str(datetime.utcnow() - self.bot.start_time) if hasattr(self.bot, 'start_time') else "N/A"
                }

            return {
                "total_guilds": total_guilds,
                "active_anti_raid": active_anti_raid,
                "recent_events": recent_events,
                "bot_stats": bot_stats,
                "timestamp": datetime.utcnow().isoformat()
            }

        except Exception as e:
            return {"error": str(e)}

    def get_guilds_list(self) -> list:
        """Получение списка серверов"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute('''
                SELECT gs.guild_id, gs.anti_raid_enabled, gs.automod_links_enabled,
                       COUNT(gs2.event_type) as recent_events
                FROM guild_settings gs
                LEFT JOIN guild_stats gs2 ON gs.guild_id = gs2.guild_id 
                    AND gs2.created_at >= ?
                GROUP BY gs.guild_id
            ''', ((datetime.utcnow() - timedelta(hours=24)).isoformat(),))

            guilds = []
            for row in cursor.fetchall():
                guilds.append({
                    "guild_id": row[0],
                    "anti_raid_enabled": bool(row[1]),
                    "automod_enabled": bool(row[2]),
                    "recent_events": row[3]
                })

            conn.close()
            return guilds

        except Exception as e:
            return [{"error": str(e)}]

    def get_guild_stats(self, guild_id: int) -> dict:
        """Получение статистики конкретного сервера"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            # Настройки сервера
            cursor.execute(
                "SELECT * FROM guild_settings WHERE guild_id = ?",
                (guild_id,)
            )
            settings = cursor.fetchone()

            # Статистика событий
            cursor.execute('''
                SELECT event_type, COUNT(*) 
                FROM guild_stats 
                WHERE guild_id = ? AND created_at >= ?
                GROUP BY event_type
            ''', (guild_id, (datetime.utcnow() - timedelta(hours=24)).isoformat()))

            events = dict(cursor.fetchall())

            conn.close()

            return {
                "settings": {
                    "guild_id": settings[0] if settings else None,
                    "log_channel_id": settings[1] if settings else None,
                    "anti_raid_enabled": bool(settings[5]) if settings else False,
                    "automod_enabled": bool(settings[6]) if settings else False
                } if settings else {},
                "recent_events": events,
                "timestamp": datetime.utcnow().isoformat()
            }

        except Exception as e:
            return {"error": str(e)}

    def run(self, host='0.0.0.0', port=5000, debug=False):
        """Запуск веб-сервера"""
        self.app.run(host=host, port=port, debug=debug)


def run_dashboard():
    """Запуск дашборда в отдельном потоке"""
    dashboard = WebDashboard()
    dashboard.run()


if __name__ == '__main__':
    run_dashboard()