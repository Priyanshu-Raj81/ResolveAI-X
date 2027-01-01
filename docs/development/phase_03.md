# Phase 3 Â· monitoring and incident lab

Use Windows PowerShell at the repository root, Docker Desktop with Linux
containers and the [project virtual environment](../../README.md). The lab
needs additional memory for Grafana, Jaeger and Prometheus. Allow several
minutes for cold starts. Only use synthetic requests.

## Disposable lab

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
docker --host npipe:////./pipe/docker_engine build --pull=false -t resolveai-x-phase3:local .
.\.venv\Scripts\python.exe scripts/lab.py up
.\.venv\Scripts\python.exe scripts/lab.py status
.\.venv\Scripts\python.exe scripts/lab.py check
.\.venv\Scripts\python.exe scripts/lab.py demo
```

The script picks a random Compose project, loopback ports and credentials.
It uses resolveai_x_test, separate volumes, the local Docker socket and its
own environment. It never reads the development database credentials. Use the
printed URLs or status to inspect the lab. The order-only fixture module is
mounted read-only and excluded from the normal image. There is no fault HTTP API.

The check command validates Prometheus and Alertmanager configuration and runs
rule tests for outage duration, 5xx ratios, readiness filtering and declines.
Run one cycle by replacing `demo` with a name below. Each cycle resets the
fixture in a finally block. A running watcher releases it after about 120
seconds even if the driver exits. For immediate cancellation use reset from
a second shell. Wait for the alert window to clear before repeating.

| Name | What changes inside lab Order | Expected alert |
| --- | --- | --- |
| redis | Unreachable loopback Redis client, SQL counts bypass | RedisUnavailable |
| database | Unreachable loopback PostgreSQL client | DatabaseUnavailable |
| payment | HTTPX targets a closed container loopback port | PaymentUnavailable |
| pool | Hold at most the six local Order connections | PoolExhausted |
| latency | Delay only outbound checkout by 1.6 seconds | HighLatency |
| config | Reject a negative timeout in a separate settings object | InvalidConfiguration |

These test dependency reachability from Order. No shared container is stopped.
The invalid configuration never replaces live settings. A failed Payment call
can leave a synthetic uncertain order for explicit reconciliation. Successful
recovery probes use new orders. A burst of 503s can separately trigger the
error ratio alert.

```powershell
.\.venv\Scripts\python.exe scripts/lab.py reset
.\.venv\Scripts\python.exe scripts/lab.py down
```

Down removes **only the current randomly named lab** with its volumes and
local credentials. Save the ignored .rx-lab/<project>/results.json first if
needed. Never use global prune or remove the development database volume.

## Monitoring an ordinary local checkout

This optional overlay recreates this project's APIs. Run it separately from
fault experiments. Keep the same .env and database volume as Phase 2.

```powershell
if (-not (Test-Path .env)) { .\.venv\Scripts\python.exe scripts/init_env.py }
.\.venv\Scripts\python.exe scripts/init_monitoring.py
docker compose -f compose.yaml -f compose.monitoring.yaml up -d --build
docker compose -f compose.yaml -f compose.monitoring.yaml ps
docker compose -f compose.yaml -f compose.monitoring.yaml down
```

All published ports bind to 127.0.0.1. Control defaults to 8102, Prometheus
9090, Alertmanager 9093, Grafana 3000 and Jaeger 16686. Override CONTROL_PORT,
PROM_PORT, ALERT_PORT, GRAFANA_PORT and JAEGER_PORT before startup.
Grafana uses admin and the generated .rx-monitor/grafana file. Keep that file
and .rx-monitor/webhook private. For the disposable stack substitute its
.rx-lab/<project> directory. Collector ports are internal. The base stack
still runs without any monitoring containers.

## Investigate an alert

1. Open Grafana's ResolveAI-X folder. Compare service health, errors and p95
   against dependency availability, checked-out connections, CPU and RSS.
   No traffic means p95 may be absent. These resources describe API processes.
2. In Prometheus inspect Targets, Alerts and the rule's metric. Change the
   expressions and hold times in [rules.yml](../../monitoring/prometheus/rules.yml)
   and restart Prometheus after validation. Defaults are short for the lab.
   The 45-second checkout error ratio counts 5xx. A simulated 402 decline is
   excluded. The HTTP failures counter includes all 4xx and 5xx.
3. Follow the delivery in Alertmanager. The authenticated webhook receives a
   numeric observed annotation. The deterministic [baseline](../../control/diagnosis.py)
   maps it to a severity, human-readable symptom and next check. This is a
   diagnostic suggestion, never authority to execute a fix.
4. Read GET /incidents for the latest 100, GET /incidents/{id} for a timeline.
   POST /webhooks/alertmanager and PATCH /incidents/{id} require the bearer
   secret. Use the control /docs schema. Acknowledge with status acknowledged.
   After a cleared notification, verify /ready, Redis and two paid checkouts
   before changing recovering to resolved. Duplicate or illegal PATCH returns 409.
5. Search Jaeger by the X-Trace-ID response header. Match X-Request-ID in
   Order and Payment JSON logs. Look for the outbound payment span, child
   Payment request, SQL transactions and Redis invalidation. Prometheus keeps
   up to two hours or 256 MB. Jaeger keeps up to 500 recent traces in memory.
   The journal persists across control restarts in its own volume.

See [data flow and privacy](../architecture/observability.md).

## Verification record ? 2027-01-01

These recovery traces were observed in the disposable lab. They are examples
from that run, not permanent Jaeger links. Each recorded cycle delivered a
real firing notification, replayed the same alert with synthetic private fields,
acknowledged it, received a clear after reset and passed two paid checkouts.
The driver matched Order and Payment JSON logs by both request ID and trace ID.
Jaeger showed the outbound HTTPX call, Payment child request, transactions in
both services and Redis invalidation within the recovery trace.

| Lab incident | Rule | First sample | Recovery trace ID |
| --- | --- | --- | --- |
| 1 | RedisUnavailable | 0 | c7c144b4c417b9b783be224760c47398 |
| 2 | DatabaseUnavailable | 0 | f185d3e74bcf97661d6cd1af33cd2f36 |
| 4 | PaymentUnavailable | 0 | ba043bc92682cac043befb4417cd0435 |
| 7 | InvalidConfiguration | 0 | 595eeb847bd458408da5425288c8ee8b |
| 8 | PoolExhausted | 1 | be2cb65f86860cf1b701053c4b552cca |
| 12 | HighLatency | 2.425 s | 012674376c1aafb3d0ababed096e476d |

The first combined run timed out waiting for a new latency incident because
the pool timeout had already raised that alert. The fixture reset automatically.
The driver now waits for the existing rule to clear before injecting the next
fault. A standalone latency rerun passed after the fix. Other alerts,
including checkout 5xx bursts, can fire during a cycle.
They have separate timelines and are not counted as successful experiments.

Grafana's API returned both dashboards and the data source proxy returned
up=1 for Order, Payment and Control. The pool reached 100% and the Order
database timeout counter reached 1. After restarting only the lab Control
container, Docker assigned a new loopback port. Discover it with status.
All six incidents retained their original rule, sample, resolved status and
four timeline entries on that port.

Reproduce the application and configuration checks from the repository root.
The first four commands use the project virtual environment. Run the final
command while the disposable stack is up.

```powershell
.\.venv\Scripts\python.exe -m pytest -q --tb=short --durations=4
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe scripts/lab.py check
```
