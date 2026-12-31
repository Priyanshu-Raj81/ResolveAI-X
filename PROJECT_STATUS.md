# Project status

**2026-12-31 | Phase 2 complete | PostgreSQL and Redis | Version 0.2.0**

## Current implementation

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
| Windows startup and shutdown | [README](README.md) |
| Credentials, migrations, seed and recovery | [Phase 2 guide](docs/development/phase_02.md) |
| ER diagram and service boundaries | [Database architecture](docs/architecture/database.md) |
| Pool and data model | [Database](storage/database.py), [ORM tables](storage/models.py), [initial migration](migrations/versions/0001_checkout.py) |
| Order | [Routes](order_service/main.py), [Payment client](order_service/payment_client.py), [transactions](order_service/store.py), [cache](order_service/cache.py) |
| Payment | [Payment simulation](payment_service/main.py) |
| Tests | [Temporary services](tests/conftest.py), [API cases](tests/test_services.py), [live HTTP](tests/test_live.py), [storage](tests/test_storage.py) |

## Verification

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
- The [roadmap](PROJECT_PLAN.md) places observability in Phase 3.
  No monitoring or AI features were started.
