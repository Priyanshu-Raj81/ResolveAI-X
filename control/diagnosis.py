"""Deterministic baseline using the firing sample supplied by Prometheus."""

RULES = {
    "ServiceUnavailable": (
        "critical",
        "up",
        "Check process health and scrape connectivity.",
    ),
    "PaymentUnavailable": (
        "critical",
        "rx_payment_available",
        "Check the Order to Payment readiness call.",
    ),
    "DatabaseUnavailable": (
        "critical",
        "rx_db_available",
        "Check database connectivity and table access.",
    ),
    "PoolExhausted": (
        "critical",
        "rx_db_pool_utilization",
        "Inspect long transactions and checked-out connections.",
    ),
    "RedisUnavailable": (
        "warning",
        "rx_redis_available",
        "Check Redis PING and verify the database fallback.",
    ),
    "HighErrorRate": (
        "critical",
        "rx:api_error_ratio",
        "Compare checkout failures with dependency spans.",
    ),
    "HighLatency": (
        "warning",
        "rx:api_p95_seconds",
        "Compare HTTP and database span durations.",
    ),
    "InvalidConfiguration": (
        "warning",
        "rx_lab_config_valid",
        "Check rejected payment timeout settings.",
    ),
}


def diagnose(name: str, value: float) -> dict:
    severity, metric, advice = RULES[name]
    if name in {"HighErrorRate", "PoolExhausted"}:
        evidence = f"{value:.1%}"
    elif name == "HighLatency":
        evidence = f"{value:.3f} seconds"
    elif value == 0:
        evidence = "check failed"
    else:
        evidence = "unexpected sample"
        advice = "Recheck the metric before attributing this alert."
    return {
        "severity": severity,
        "metric": metric,
        "diagnosis": f"{evidence}. {advice}",
    }
