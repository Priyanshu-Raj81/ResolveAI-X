# Project status

**2027-01-02 | Phase 4 complete | Dependency graph and local retrieval | Version 0.4.0**

## Phase 4

- [Graph API](control/dependencies.py) reads bounded Jaeger samples, separates
  configured monitoring links and estimates possible caller impact. Alert
  timing and graph proximity are evidence for investigation only.
- [Knowledge commands](knowledge/__main__.py) load reviewed runbooks, use
  the CPU Sentence Transformers MiniLM ONNX model and rank cited passages
  with pgvector and PostgreSQL full-text search. No agent or external
  document processing was introduced.
- [Setup and evaluation](docs/development/phase_04.md) and
  [architecture](docs/architecture/phase_04.md) describe local use.
  Ten runbooks produced 70 chunks and repeat indexing published zero.
  At K=3 both methods reached 1.0 recall and 0.3889 precision. Semantic
  MRR was 1.0 and hybrid MRR was 0.9583. Both abstained twice.
- Eight Phase 4 tests passed against a private PostgreSQL instance.
  The supplemental 82-test run passed with 102 deprecation warnings from
  the temporary TCP Redis double. Docker Desktop returned HTTP 500, so
  the normal Compose test fixture and real Redis were unavailable.
  Temporary Jaeger verified four checkout edges and the Control journal link.
- No checkout database, migration or shared Docker engine changes were needed.

## Phase 3

- [Monitoring overlay](compose.monitoring.yaml) with JSON request logs,
  Prometheus, Grafana, OTLP Collector, Jaeger and Alertmanager.
- The FastAPI control service stores allowlisted alert snapshots, deterministic
  diagnoses and incident history in a dedicated SQLite volume. Webhook and
  status writes require a bearer secret.
- The [isolated lab](docs/development/phase_03.md) injects faults only in the
  disposable Order process. See the [architecture](docs/architecture/observability.md).
- No AI agent, external notification, remediation or new checkout migration.

### Phase 3 verification

- All 74 tests passed in 100.09 seconds without warnings with
  `python -m pytest -q --tb=short --durations=4`. Ruff lint, format and
  pip dependency checks passed. The disposable lab was removed after verification.
- Six synthetic incidents reached resolved after reset. The first combined run
  passed five cycles. A latency alert from pool saturation overlapped the final
  fixture. Added a baseline check and verified latency separately. The [run
  record](docs/development/phase_03.md) includes trace IDs and measured samples.
- Verified dual-service JSON logs, Jaeger traces, duplicate alerts, sanitized
  storage and six unchanged timelines across a Control restart.
- Prometheus and Alertmanager checks and rule tests passed. Both dashboards
  were provisioned and the Grafana proxy returned three healthy targets.

## Phase 2 history | 2026-12-31

### Checkout implementation

- Preserved the [checkout](order_service/checkout.html) and Phase 1 API
  contracts. Added durable Order and Payment records, retry keys, explicit
  reconciliation and separate dependency readiness endpoints.
- Dedicated PostgreSQL 16 database `resolveai_x_db`, Docker volume
  `resolveai-x_pgdata` and Redis 7. Use only this project's [Compose file](compose.yaml)
  and generated local configuration. No other project's database is needed.
- Python 3.12.12 environment with SQLAlchemy 2.0.59, Psycopg 3.3.11,
  Alembic 1.20.1, Pydantic Settings 2.16.4 and redis-py 7.4.1.
  [Runtime dependencies](requirements.txt) and [developer tools](requirements-dev.txt)
  are installed in the project virtual environment.

## Where to start

| Area | Reference |
| --- | --- |
| Monitoring, fault injection, reset and evidence | [Phase 3 guide](docs/development/phase_03.md) |
| Windows startup and shutdown | [README](README.md) |
| Credentials, migrations, seed and recovery | [Phase 2 guide](docs/development/phase_02.md) |
| ER diagram and service boundaries | [Database architecture](docs/architecture/database.md) |
| Pool and data model | [Database](storage/database.py), [ORM tables](storage/models.py), [initial migration](migrations/versions/0001_checkout.py) |
| Order | [Routes](order_service/main.py), [Payment client](order_service/payment_client.py), [transactions](order_service/store.py), [cache](order_service/cache.py) |
| Payment | [Payment simulation](payment_service/main.py) |
| Tests | [Temporary services](tests/conftest.py), [API cases](tests/test_services.py), [live HTTP](tests/test_live.py), [storage](tests/test_storage.py) |

## Phase 2 verification

- Alembic upgraded the new project database to `0001_checkout`. Alembic
  check reported no pending schema changes. Docker marked the four running
  services healthy and the one-shot migration exited successfully.
- Both processes served HTTP 200 from health and readiness. An actual seed
  request returned 504 after Payment committed. PostgreSQL showed an
  uncertain order and paid payment. Reconciliation returned 200 with the
  original payment ID. Repeated seeding left exactly two orders, two keys
  and two matching payments, one approved and one declined.
- The counts endpoint returned a cache miss followed by a hit with identical
  counts. Redis holds only a temporary aggregate.
- The first 58 tests passed with a pytest cache permission warning. Moved
  pytest state to the ignored .pytest_tmp directory. An added direct
  concurrency test then received 503 on six simultaneous requests. Increased
  the connection timeout from 2 to 8 seconds, made it configurable and
  added sanitized database error logging. The original cause is unconfirmed.

- A subsequent restart exceeded the original six-second Docker probe
  timeout. Direct Payment readiness returned 200. Increased probe timeout
  and startup grace for both APIs while retaining dependency checks.
- Initial Phase 2 verification with `python -m pytest -q --tb=short --durations=4` on a fresh
  isolated project passed all 60 tests in 96.00 seconds with no warnings.
  Both six-request duplicate tests passed. Coverage includes rollback, pool
  cleanup, table ownership, Redis failure, TTL, invalidation, database outage,
  lost responses and a failed Order write after Payment committed.
- Ruff lint, format and pip dependency checks passed. Implementation commit
  `9b84db2` includes the storage layers, Compose setup and automated tests.

### Phase 2 readability review

- Before refactoring, all 60 tests passed in 77.05 seconds. After refactoring,
  all 69 passed in 78.24 seconds. Both runs used the same pytest command and
  separate disposable PostgreSQL and Redis instances.
- Nine additional cases cover unexpected readiness bodies, a payment that
  contradicts the requested decline, replay without another Payment call and
  invalid cached counts. Both OpenAPI documents matched their baseline.
- Ruff lint, format and pip dependency checks passed. The development stack
  was left untouched during the review.

## Operating limits

- The machine had under 500 MiB free during a loaded run. Allow Docker
  time to start. Use the explicit .venv interpreter on Windows. Avoid
  unrelated workloads while running the full suite.
- Reconciliation is explicit or triggered by a matching retry. No background
  worker runs. Keep the same order ID or key until the outcome is known.
  Without either identifier a lost response cannot be reliably replayed.
- Aggregate counts can lag until TTL expiry. Individual orders come from
  PostgreSQL. Keep .env private and paired with the project volume.
- Phase 3 is local and synthetic. Thresholds are lab settings. The control
  journal assumes one target per job. Jaeger traces expire on restart.
