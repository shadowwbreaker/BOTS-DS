import yaml
import os
from typing import Dict, Any

class Config:
    """
    Class for managing server configuration via YAML files.
    """
    def __init__(self):
        self.default_config = {
            "anti_raid": {
                "enabled": True,
                "min_account_age_hours": 24,
                "temp_role_duration_hours": 48
            },
            "automod": {
                "enabled": True,
                "allowed_domains": ["youtube.com", "github.com", "twitch.tv"]
            },
            "report_system": {
                "enabled": True,
                "auto_close_hours": 24
            }
        }

    async def get_guild_config(self, guild_id: int) -> Dict[str, Any]:
        """Get configuration for specific server"""
        config_path = f"configs/guild_{guild_id}.yaml"
        if os.path.exists(config_path):
            with open(config_path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f)
        return self.default_config

    async def update_guild_config(self, guild_id: int, updates: Dict[str, Any]):
        """Update server configuration"""
        config = await self.get_guild_config(guild_id)
        config.update(updates)

        # FIX: Creating configs folder
        os.makedirs("configs", exist_ok=True)
        config_path = f"configs/guild_{guild_id}.yaml"
        with open(config_path, 'w', encoding='utf-8') as f:
            yaml.safe_dump(config, f, allow_unicode=True)