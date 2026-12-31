"""Cache only aggregate operational counts. Checkout never reads Redis."""

import json
import logging

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from order_service.store import status_counts
from storage.database import Database, Settings

logger = logging.getLogger("uvicorn.error.order")
KEY = "resolveai-x:v1:order-counts"


class CountsCache:
    def __init__(self, settings: Settings):
        self.ttl = settings.cache_ttl
        self.client = Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            password=settings.password("redis"),
            socket_timeout=0.25,
            socket_connect_timeout=0.25,
            retry=Retry(NoBackoff(), 0),
            decode_responses=True,
        )

    def invalidate(self):
        try:
            self.client.delete(KEY)
        except RedisError:
            logger.warning("Order count cache invalidation unavailable")

    def available(self) -> bool:
        try:
            return self.client.ping()
        except RedisError:
            return False

    def counts(self, db: Database) -> tuple[dict[str, int], str]:
        try:
            cached = self.client.get(KEY)
            if cached is not None:
                data = json.loads(cached)
                if isinstance(data, dict) and all(
                    key in {"pending", "uncertain", "confirmed", "declined", "conflict"}
                    and type(value) is int
                    and value >= 0
                    for key, value in data.items()
                ):
                    return data, "hit"
        except (ValueError, RedisError):
            return status_counts(db), "bypass"

        counts = status_counts(db)
        try:
            self.client.set(KEY, json.dumps(counts), ex=self.ttl)
        except RedisError:
            return counts, "bypass"
        return counts, "miss"
