# Incorrect configuration

Incident type: configuration
Service: configuration
Document version: 1

## Symptoms

Settings validation rejects the payment timeout or an application points to the wrong service port.

## Possible causes

Invalid environment variable, missing secret mount, stale override or incorrect units.

## Required evidence

Record rejected field names, expected types, deployment revision and service DNS names. Exclude secret values.

## Investigation steps

Compare required settings with the example configuration and verify timeout bounds. Check container versus host port mapping.

## Permitted remediation options

Reset the invalid configuration fixture. Request a reviewed correction to the specific setting and validate before reload.

## Recovery verification

Confirm settings validation passes, readiness recovers and the expected dependency receives a request.

## Escalation conditions

Escalate suspected secret exposure or a change affecting multiple environments.
