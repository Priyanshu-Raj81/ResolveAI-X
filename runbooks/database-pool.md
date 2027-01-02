# Database connection exhaustion

Incident type: database-pool
Service: postgresql
Document version: 1

## Symptoms

Checkout waits for a SQLAlchemy connection. PoolExhausted fires and /orders may return 503 after eight seconds.

## Possible causes

Long transactions, leaked sessions, a blocked write or demand above the six-connection limit.

## Required evidence

Capture checked-out connections, pool utilization, database timeout deltas and SQL span durations per service.

## Investigation steps

Compare Order and Payment pools. Inspect transaction age and lock waits using read-only database statistics. Distinguish a reachable but full pool from failed connectivity.

## Permitted remediation options

In the disposable lab release the connection holders with reset. Ask the service owner to review session cleanup before changing capacity.

## Recovery verification

Confirm connections return below the limit, timeouts stop increasing and two synthetic checkouts succeed.

## Escalation conditions

Escalate sustained lock waits or repeated saturation to the database owner. Do not terminate sessions automatically.
