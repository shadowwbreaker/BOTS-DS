import time
from collections import defaultdict


class RateLimiter:
    def __init__(self):
        self.user_limits = defaultdict(list)
        self.guild_limits = defaultdict(list)

    def check_user_limit(self, user_id: int, action: str, limit: int, window: int) -> bool:
        """Check user limit"""
        key = f"{user_id}_{action}"
        now = time.time()

        # Remove old records
        self.user_limits[key] = [t for t in self.user_limits[key] if now - t < window]

        if len(self.user_limits[key]) >= limit:
            return False

        self.user_limits[key].append(now)
        return True