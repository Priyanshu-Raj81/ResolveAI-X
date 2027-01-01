"""Per-app registries avoid duplicate collectors in tests and in-process demos."""

import psutil
from prometheus_client import (
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from prometheus_client.exposition import CONTENT_TYPE_LATEST
from starlette.responses import Response


class Metrics:
    def __init__(self, service: str):
        self.registry = registry = CollectorRegistry()
        self.requests = Counter(
            "rx_http_requests",
            "Completed requests",
            ["endpoint", "status"],
            registry=registry,
        )
        self.failures = Counter(
            "rx_http_failures",
            "HTTP 4xx and 5xx responses",
            ["endpoint"],
            registry=registry,
        )
        self.latency = Histogram(
            "rx_http_duration_seconds", "HTTP duration", ["endpoint"], registry=registry
        )
        self.active = Gauge(
            "rx_active_requests", "Requests in progress", registry=registry
        )
        self.timeouts = Counter(
            "rx_db_timeouts", "Pool or statement timeouts", registry=registry
        )
        self.available = Gauge(
            "rx_service_available", "Process serving metrics", registry=registry
        )
        self.available.set(1)
        process = psutil.Process()
        Gauge(
            "rx_process_resident_bytes", "API process RSS", registry=registry
        ).set_function(lambda: process.memory_info().rss)
        Gauge(
            "rx_process_cpu_seconds_total", "Process CPU seconds", registry=registry
        ).set_function(lambda: sum(process.cpu_times()[:2]))
        if service != "control":
            self.connections = Gauge(
                "rx_db_connections", "Checked out connections", registry=registry
            )
            self.utilization = Gauge(
                "rx_db_pool_utilization",
                "Fraction of maximum connections checked out",
                registry=registry,
            )
            self.database = Gauge(
                "rx_db_available",
                "Last connectivity check outside saturation",
                registry=registry,
            )
        if service == "order":
            self.payment = Gauge(
                "rx_payment_available",
                "Payment readiness from Order",
                registry=registry,
            )
            self.redis = Gauge(
                "rx_redis_available", "Redis PING succeeded", registry=registry
            )

    def scrape(self, state) -> Response:
        db = getattr(state, "db", None)
        if db is not None:
            used = db.engine.pool.checkedout()
            self.connections.set(used)
            self.utilization.set(used / db.capacity)
            if used < db.capacity:
                self.database.set(int(db.ready(*state.tables)))
        cache = getattr(state, "cache", None)
        if cache is not None:
            self.redis.set(int(cache.available()))
        return Response(
            generate_latest(self.registry),
            headers={"Content-Type": CONTENT_TYPE_LATEST},
        )
