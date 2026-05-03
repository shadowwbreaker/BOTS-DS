import json
import aiofiles
import os
from datetime import datetime


class BackupSystem:
    """
    Server settings backup system.
    """

    def __init__(self, db, config):
        self.db = db
        self.config = config

    async def create_backup(self, guild_id: int):
        """Create backup of server settings"""
        try:
            # Create backups folder if it doesn't exist
            os.makedirs("backups", exist_ok=True)

            settings = await self.db.get_guild_settings(guild_id)
            config = await self.config.get_guild_config(guild_id)

            backup_data = {
                'settings': {
                    'log_channel_id': settings[0],
                    'trusted_role_id': settings[1],
                    'temp_role_id': settings[2],
                    'min_account_age_hours': settings[3],
                    'temp_role_duration_hours': settings[4],
                    'anti_raid_enabled': settings[5],
                    'automod_links_enabled': settings[6]
                },
                'config': config,
                'timestamp': datetime.utcnow().isoformat(),
                'guild_id': guild_id
            }

            backup_file = f'backups/guild_{guild_id}_{datetime.utcnow().strftime("%Y%m%d_%H%M%S")}.json'

            async with aiofiles.open(backup_file, 'w', encoding='utf-8') as f:
                await f.write(json.dumps(backup_data, indent=2, ensure_ascii=False))

            print(f"✅ Backup created: {backup_file}")
            return backup_file

        except Exception as e:
            print(f"❌ Backup creation error: {e}")
            return None

    async def restore_backup(self, guild_id: int, backup_file: str):
        """Restore from backup"""
        try:
            async with aiofiles.open(backup_file, 'r', encoding='utf-8') as f:
                backup_data = json.loads(await f.read())

            # Restore database settings
            settings = backup_data['settings']
            await self.db.set_guild_settings(
                guild_id,
                log_channel_id=settings['log_channel_id'],
                trusted_role_id=settings['trusted_role_id'],
                temp_role_id=settings['temp_role_id'],
                min_account_age_hours=settings['min_account_age_hours'],
                temp_role_duration_hours=settings['temp_role_duration_hours'],
                anti_raid_enabled=settings['anti_raid_enabled'],
                automod_links_enabled=settings['automod_links_enabled']
            )

            # Restore configuration
            await self.config.update_guild_config(guild_id, backup_data['config'])

            print(f"✅ Backup restored: {backup_file}")
            return True

        except Exception as e:
            print(f"❌ Backup restoration error: {e}")
            return False

    async def list_backups(self, guild_id: int):
        """List backups for server"""
        try:
            backups = []
            if os.path.exists("backups"):
                for file in os.listdir("backups"):
                    if file.startswith(f"guild_{guild_id}_"):
                        backups.append(file)
            return sorted(backups)
        except Exception as e:
            print(f"❌ Error getting backup list: {e}")
            return []