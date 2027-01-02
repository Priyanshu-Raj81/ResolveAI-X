# High CPU utilization

Incident type: high-cpu
Service: container
Document version: 1

## Symptoms

Processor usage stays high, throughput falls and response queues grow.

## Possible causes

Tight loops, retry storms, expensive serialization or CPU quota throttling.

## Required evidence

Collect the rate of process CPU seconds, available cores, container throttling statistics and request rate.

## Investigation steps

Compare CPU per request before and after the change. Check for retries and identify the busy process using read-only diagnostics.

## Permitted remediation options

Reduce synthetic traffic or stop the approved load fixture. Request review of expensive code or a quota change.

## Recovery verification

CPU returns to baseline at the same request rate and p95 latency normalizes.

## Escalation conditions

Escalate saturation at idle or contention across unrelated workloads.
