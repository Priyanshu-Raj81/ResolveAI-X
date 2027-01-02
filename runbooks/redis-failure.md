# Redis connection failure

Incident type: redis-failure
Service: redis
Document version: 1

## Symptoms

Operational counts show X-Cache bypass and Order readiness reports degraded Redis. Checkout can still succeed.

## Possible causes

Redis unavailable, incorrect host or port, authentication mismatch or socket timeout.

## Required evidence

Read rx_redis_available, Redis PING spans, cache response headers and PostgreSQL readiness.

## Investigation steps

Compare counts endpoint behaviour with checkout. Check the configured Redis service name and secret presence without reading secret values.

## Permitted remediation options

Reset the disposable cache client fault. Request an approved correction to cache routing if the issue persists. Never flush shared Redis.

## Recovery verification

Confirm a successful PING and a cache hit on a repeated counts request before expiry.

## Escalation conditions

Escalate if database load rises during bypass or counts remain inconsistent after the TTL.
