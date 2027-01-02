# Memory exhaustion

Incident type: memory-exhaustion
Service: container
Document version: 1

## Symptoms

RSS grows across requests, a container is OOM killed or exits with code 137.

## Possible causes

Unbounded cache, retained objects, excessive concurrency or a memory limit below the working set.

## Required evidence

Capture process resident bytes, container memory limit, OOMKilled state, exit reason and restart timestamps.

## Investigation steps

Compare RSS before and after traffic drops. Check whether the runtime recorded an out-of-memory event. Exit code alone is insufficient.

## Permitted remediation options

Reduce synthetic load. Ask the owner to review bounded buffers or approve an isolated restart after collecting evidence.

## Recovery verification

Confirm stable RSS under repeatable load and no new OOM events or restarts.

## Escalation conditions

Escalate host memory pressure, multiple affected containers or repeated kills immediately.
