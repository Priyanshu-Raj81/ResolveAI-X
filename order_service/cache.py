"""Cache only aggregate operational counts. Checkout never reads Redis."""

import json
from typing import Literal

from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from observability.tracing import dependency_span
from order_service.store import status_counts
from storage.database import Database, Settings

KEY = "resolveai-x:v1:order-counts"
ORDER_STATUSES = {"pending", "uncertain", "confirmed", "declined", "conflict"}


def valid_counts(data: object) -> bool:
    """Only trust a map of known order statuses to non-negative integers."""
    if not isinstance(data, dict):
        return False
    for status, count in data.items():
        if status not in ORDER_STATUSES:
            return False
        # JSON booleans are not counts, even though bool subclasses int.
        if type(count) is not int or count < 0:
            return False
    return True


class CountsCache:
    def __init__(self, settings: Settings) -> None:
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

    def invalidate(self) -> None:
        try:
            with dependency_span("redis DELETE"):
                self.client.delete(KEY)
        except RedisError:
            return  # TTL bounds stale counts when Redis is unavailable.

    def available(self) -> bool:
        try:
            with dependency_span("redis PING"):
                return self.client.ping()
        except RedisError:
            return False

    def counts(
        self, db: Database
    ) -> tuple[dict[str, int], Literal["hit", "miss", "bypass"]]:
        try:
            with dependency_span("redis GET"):
                cached = self.client.get(KEY)
            cached_counts = json.loads(cached) if cached is not None else None
        except (ValueError, RedisError):
            return status_counts(db), "bypass"

        if valid_counts(cached_counts):
            return cached_counts, "hit"

        counts = status_counts(db)
        try:
            with dependency_span("redis SET"):
                self.client.set(KEY, json.dumps(counts), ex=self.ttl)
        except RedisError:
            return counts, "bypass"
        return counts, "miss"
