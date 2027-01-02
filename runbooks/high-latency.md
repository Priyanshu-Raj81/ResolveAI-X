# High API latency

Incident type: high-latency
Service: order
Document version: 1

## Symptoms

Slow checkout responses, high p95 duration or delayed HTTP replies despite success.

## Possible causes

Downstream wait, SQL lock contention, CPU throttling or the controlled latency fixture.

## Required evidence

Gather rx:api_p95_seconds, traffic volume, active requests and representative slow and normal traces.

## Investigation steps

Compare durations on the longest path. Separate Payment HTTP time from database waits and check the sample volume over 45 seconds.

## Permitted remediation options

Remove the lab delay with reset. Request a reviewed rollback if the timing regression follows a release.

## Recovery verification

Verify successful checkouts and p95 below the configured threshold over a complete fresh observation window.

## Escalation conditions

Escalate rising timeouts or a latency increase affecting multiple services.
