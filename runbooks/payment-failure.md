# Payment service failure

Incident type: payment-failure
Service: payment
Document version: 1

## Symptoms

Orders remain uncertain or fail after an HTTPX timeout. PaymentUnavailable fires.

## Possible causes

Payment process failure, DNS resolution failure, a slow payment database or an invalid downstream reply.

## Required evidence

Collect Order and Payment readiness, client span duration, HTTP status and matching trace ID.

## Investigation steps

Follow the Order client span to the Payment server span. Check whether Payment committed even if Order received no reply.

## Permitted remediation options

Reset a lab routing fault. After recovery use the existing reconcile endpoint with the original synthetic order ID. Avoid a new payment key.

## Recovery verification

Verify the same payment ID is returned on replay and the order is confirmed once.

## Escalation conditions

Escalate conflicting payment records, repeated timeouts or unknown commit outcomes.
