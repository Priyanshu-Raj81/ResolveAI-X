# Phase 3 architecture

```mermaid
flowchart LR
    Client -->|POST /orders| Order
    Order -->|HTTPX + traceparent + request ID| Payment
    Order -->|order role| PG[(PostgreSQL)]
    Payment -->|payment role| PG
    Order -->|counts only| Redis
    Order & Payment & Control -->|JSON stdout| Logs[Container logs]
    Order & Payment & Control -->|OTLP HTTP| Collector --> Jaeger
    Prometheus -->|GET /metrics| Order & Payment & Control
    Grafana -->|PromQL| Prometheus
    Prometheus -->|firing and cleared| Alertmanager
    Alertmanager -->|Bearer POST| Control
    Control -->|allowlist + diagnosis| Journal[(SQLite journal)]
    Operator -->|read and acknowledge| Control
```

**Failure boundaries**. Each process owns its registry and tracer. The Collector
batches spans to the in-memory Jaeger store. A collector outage can lose spans
but does not block checkout. Health probes and scrapes generate background
traffic. Checkout recording rules select only /orders and /payments. Prometheus
`up` measures scrape success, including process loss. The application gauge
`rx_service_available` exists only while the process can answer. Readiness
and dependency gauges distinguish reachability from the ability to serve.

**Storage**. Checkout roles, the [business schema](database.md) and Alembic
history are unchanged. The single-instance control service has an independent
local volume. SQLite serializes short write transactions with BEGIN IMMEDIATE.
A unique constraint on service, rule and normalized start time makes retries
safe. This assumes a single target per job. Multiple replicas would need a
trusted target identifier. The first firing sample and diagnosis are retained.

```mermaid
stateDiagram-v2
    [*] --> open: firing
    open --> acknowledged: operator PATCH
    open --> recovering: cleared webhook
    acknowledged --> recovering: cleared webhook
    recovering --> resolved: operator verifies and PATCHes
    resolved --> [*]
```

A clear received first records open and recovering together. Replays do not
reopen incidents. A new start time creates a fresh incident. The journal stores
one timestamped timeline row per transition. The API enforces transition order.
The operator or lab runner is responsible for proving recovery before PATCH.

**Privacy**. [Control filtering](../../control/filtering.py) discards free text,
labels outside job and alertname, URLs and arbitrary metadata. Only known jobs,
known rules, UTC times and finite bounded measurements can reach the journal.
Severity and diagnosis come from local rules. Validation failures are generic.
HTTP logs use route templates, fixed error codes, random identifiers and timing.
Traces exclude SQL, values, exception text, bodies, baggage and raw headers.
Payment accepts correlation metadata from Order within this local trust boundary.
Do not expose this lab or feed it real data.

[Microsoft Presidio Analyzer](https://data-privacy-stack.github.io/presidio/analyzer/)
can identify entities in free text. This phase drops all free text, which avoids
depending on detection accuracy or installing a language model. Evaluate
recognizers, languages and missed detections before accepting any future text.
No AI processing or remediation runs here.
