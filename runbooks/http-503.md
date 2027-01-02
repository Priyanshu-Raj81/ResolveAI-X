# HTTP 503 Service Unavailable

Incident type: http-503
Service: order
Document version: 1

## Symptoms

Clients receive HTTP 503 responses and the checkout 5xx ratio increases.

## Possible causes

A dependency failed readiness, the connection pool is full or Payment cannot be reached.

## Required evidence

Capture the sanitized endpoint, status, request ID, trace ID, /ready response and current error ratio.

## Investigation steps

Identify the first failing span. Compare database connectivity, pool usage and the Payment readiness call. Separate 503 from gateway timeout 504.

## Permitted remediation options

Reset the identified lab fault. Retry only with the original idempotency key after readiness recovers.

## Recovery verification

Verify repeated successful responses, no duplicate records and a falling 5xx ratio.

## Escalation conditions

Escalate sustained unavailability, uncertain order outcomes or an unexplained error spike.
