# Container startup failure

Incident type: startup
Service: container
Document version: 1

## Symptoms

Docker reports a port binding error, missing executable, crash loop or unhealthy container immediately after launch.

## Possible causes

Published port already allocated, missing file mount, invalid entrypoint or unavailable dependency.

## Required evidence

Collect Compose service status, exit code, sanitized startup errors, health check history and published ports.

## Investigation steps

Check whether the process started. Inspect bind conflicts and mounted paths. Compare the health probe port with the internal listener.

## Permitted remediation options

Choose an unused localhost port for the project or correct the lab mount with approval. Leave unrelated processes running.

## Recovery verification

Container remains running and healthy through several probes. The expected localhost route responds.

## Escalation conditions

Escalate persistent engine errors, permission issues or missing trusted images.
