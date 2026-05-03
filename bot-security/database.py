import aiosqlite
import datetime
from typing import Optional, List, Tuple, Any


class Database:
    """
    Advanced class for working with SQLite database.
    Uses aiosqlite for asynchronous operations.
    """

    def __init__(self, db_path: str = "data/bot_data.db"):
        self.db_path = db_path
        # Define valid fields to prevent injection
        self.valid_fields = {
            'log_channel_id', 'trusted_role_id', 'temp_role_id',
            'min_account_age_hours', 'temp_role_duration_hours',
            'anti_raid_enabled', 'automod_links_enabled', 'report_channel_id'
        }

    async def init_db(self):
        """Initialize database and create tables if they don't exist."""
        import os
        os.makedirs("data", exist_ok=True)

        async with aiosqlite.connect(self.db_path) as db:
            # Table for main server settings - UPDATED with report_channel_id
            await db.execute('''
                CREATE TABLE IF NOT EXISTS guild_settings (
                    guild_id INTEGER PRIMARY KEY,
                    log_channel_id INTEGER,
                    trusted_role_id INTEGER,
                    temp_role_id INTEGER,
                    min_account_age_hours INTEGER DEFAULT 24,
                    temp_role_duration_hours INTEGER DEFAULT 48,
                    anti_raid_enabled BOOLEAN DEFAULT TRUE,
                    automod_links_enabled BOOLEAN DEFAULT TRUE,
                    report_channel_id INTEGER,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Table for temporary roles with improved structure
            await db.execute('''
                CREATE TABLE IF NOT EXISTS temporary_roles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    role_id INTEGER NOT NULL,
                    assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    remove_at TIMESTAMP NOT NULL,
                    reason TEXT
                )
            ''')

            # Table for statistics and monitoring
            await db.execute('''
                CREATE TABLE IF NOT EXISTS guild_stats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    event_data TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Indexes for query optimization
            await db.execute('''
                CREATE INDEX IF NOT EXISTS idx_temporary_roles_remove_at 
                ON temporary_roles(remove_at)
            ''')
            await db.execute('''
                CREATE INDEX IF NOT EXISTS idx_temporary_roles_guild_user 
                ON temporary_roles(guild_id, user_id)
            ''')

            await db.commit()
            print("✅ Database successfully initialized")

    async def get_guild_settings(self, guild_id: int) -> Optional[Tuple]:
        """
        Get all settings for specific server.
        Returns tuple with settings or default values.
        """
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                '''SELECT log_channel_id, trusted_role_id, temp_role_id, 
                          min_account_age_hours, temp_role_duration_hours,
                          anti_raid_enabled, automod_links_enabled, report_channel_id
                   FROM guild_settings 
                   WHERE guild_id = ?''',
                (guild_id,)
            )
            result = await cursor.fetchone()

            if result:
                return result
            else:
                # Return default values including None for report_channel_id
                return (None, None, None, 24, 48, True, True, None)

    async def set_guild_settings(self, guild_id: int, **kwargs):
        """
        Update server settings with secured parameterized queries.
        """
        # Filter and validate input fields
        updates = {}
        for key, value in kwargs.items():
            if key in self.valid_fields and value is not None:
                updates[key] = value

        if not updates:
            return

        try:
            async with aiosqlite.connect(self.db_path) as db:
                # Check existing record using parameterized query
                cursor = await db.execute(
                    'SELECT 1 FROM guild_settings WHERE guild_id = ?',
                    (guild_id,)
                )
                exists = await cursor.fetchone()

                if exists:
                    # Safe parameterized update
                    set_clause = ', '.join([f'{field} = ?' for field in updates.keys()])
                    query = f'UPDATE guild_settings SET {set_clause} WHERE guild_id = ?'
                    values = list(updates.values()) + [guild_id]
                else:
                    # Safe parameterized insert
                    columns = ['guild_id'] + list(updates.keys())
                    placeholders = ', '.join(['?'] * len(columns))
                    column_names = ', '.join(columns)
                    query = f'INSERT INTO guild_settings ({column_names}) VALUES ({placeholders})'
                    values = [guild_id] + list(updates.values())

                await db.execute(query, values)
                await db.commit()

        except Exception as e:
            print(f"❌ Database error in set_guild_settings: {e}")
            raise

    async def add_temporary_role(self, guild_id: int, user_id: int, role_id: int,
                                 hours: int, reason: str = "New account"):
        """Add temporary role with reason using parameterized query."""
        assigned_at = datetime.datetime.utcnow()
        remove_at = assigned_at + datetime.timedelta(hours=hours)

        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute('''
                    INSERT INTO temporary_roles (guild_id, user_id, role_id, assigned_at, remove_at, reason)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (guild_id, user_id, role_id, assigned_at.isoformat(), remove_at.isoformat(), reason))
                await db.commit()
        except Exception as e:
            print(f"❌ Database error in add_temporary_role: {e}")
            raise

    async def get_expired_temporary_roles(self) -> List[Tuple[int, int, int, int]]:
        """Get list of expired temporary roles with parameterized query."""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute(
                    'SELECT id, guild_id, user_id, role_id FROM temporary_roles WHERE remove_at <= ?',
                    (datetime.datetime.utcnow().isoformat(),)
                )
                return await cursor.fetchall()
        except Exception as e:
            print(f"❌ Database error in get_expired_temporary_roles: {e}")
            return []

    async def remove_temporary_role(self, role_entry_id: int):
        """Remove temporary role record by its ID with parameterized query."""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute('DELETE FROM temporary_roles WHERE id = ?', (role_entry_id,))
                await db.commit()
        except Exception as e:
            print(f"❌ Database error in remove_temporary_role: {e}")
            raise

    async def log_guild_event(self, guild_id: int, event_type: str, event_data: str = None):
        """Log server events for statistics and monitoring with parameterized query."""
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    'INSERT INTO guild_stats (guild_id, event_type, event_data) VALUES (?, ?, ?)',
                    (guild_id, event_type, event_data)
                )
                await db.commit()
        except Exception as e:
            print(f"❌ Database error in log_guild_event: {e}")

    async def get_guild_stats(self, guild_id: int, hours: int = 24) -> List[Tuple]:
        """Get server statistics for specified period in hours with parameterized query."""
        since_time = datetime.datetime.utcnow() - datetime.timedelta(hours=hours)

        try:
            async with aiosqlite.connect(self.db_path) as db:
                cursor = await db.execute(
                    '''SELECT event_type, COUNT(*), GROUP_CONCAT(event_data) 
                       FROM guild_stats 
                       WHERE guild_id = ? AND created_at >= ? 
                       GROUP BY event_type''',
                    (guild_id, since_time.isoformat())
                )
                return await cursor.fetchall()
        except Exception as e:
            print(f"❌ Database error in get_guild_stats: {e}")
            return []


def setup(bot):
    bot.add_cog(Database(bot))