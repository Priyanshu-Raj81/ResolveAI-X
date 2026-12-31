# Phase 2 | PostgreSQL and Redis

## Start on Windows

Use Docker Desktop with Linux containers and a Python 3.12 virtual
environment. From the repository root in PowerShell, run
`py -3.12 -m venv .venv` once if needed. The existing workspace has its
own interpreter. On a fresh checkout with only uv, use the interpreter
setup in the [historical guide](phase_01.md).

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if (-not (Test-Path .env)) { .\.venv\Scripts\python.exe scripts\init_env.py }
docker compose config --quiet
docker compose up --build -d --wait
docker compose ps -a
```

[init_env.py](../../scripts/init_env.py) generates independent random
passwords locally. It refuses to overwrite `.env`. Leave the private file
out of commits and logs. Avoid sharing expanded Compose configuration.
Existing volumes keep their original login credentials. Changing the file
alone does not rotate them.

The Compose project `resolveai-x` starts a dedicated PostgreSQL 16 cluster
with database `resolveai_x_db` in volume `resolveai-x_pgdata`. Never point
it at another project, a shared cluster or an existing volume. No import
from the old in-memory payment history is possible.

| Service | Loopback port | Internal address |
| --- | --- | --- |
| Order | 8100 | order:8000 |
| Payment | 8101 | payment:8000 |
| PostgreSQL | 55432 | db:5432 |
| Redis | 56379 | redis:6379 |

For a port conflict change the corresponding port in `.env` before startup.
Native processes read `RX_DB_HOST`, `RX_DB_PORT`, `RX_REDIS_HOST`,
`RX_REDIS_PORT` and `PAYMENT_SERVICE_URL`. Compose assigns internal service
names and container ports automatically. See the [configuration template](../../.env.example)
and the [README](../../README.md) for native startup.

Each API has a four-connection SQLAlchemy pool with up to two overflow
connections and an eight-second pool wait. RX_DB_CONNECT_TIMEOUT defaults to
8 seconds for a new connection. PostgreSQL limits individual statements to
10 seconds. These limits are separate from the downstream HTTP timeout.

## Migrate

A one-shot `migrate` container runs Alembic after PostgreSQL is healthy.
Its successful exit code is 0. Payment waits for migration success and Order
waits for Payment readiness. API health checks use a 90-second startup
grace period and allow 25 seconds for the probe process on slow hosts.
A successful probe makes the container healthy immediately. The initial migration creates two runtime
logins and grants access only to the tables and columns each service needs.

To inspect or apply migrations manually from Windows with this project's
database container running and no other migration in progress:

```powershell
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic check
```

Expected head is `0001_checkout`. For a future schema change, edit the
models, generate a new revision using `alembic revision --autogenerate -m "describe change"`
from the virtual environment, and review constraints, grants and data
conversion by hand. Test upgrades on a disposable project first. Downgrading
the initial revision drops the application tables and roles. Never run that
downgrade on retained data. For normal shutdown use `docker compose down`
without volume removal.

## Synthetic seed and verification

```powershell
Invoke-RestMethod http://127.0.0.1:8101/health
Invoke-RestMethod http://127.0.0.1:8101/ready
Invoke-RestMethod http://127.0.0.1:8100/health
Invoke-RestMethod http://127.0.0.1:8100/ready
.\.venv\Scripts\python.exe scripts\seed.py
curl.exe -i http://127.0.0.1:8100/operations/order-counts
curl.exe -i http://127.0.0.1:8100/operations/order-counts
```

[seed.py](../../scripts/seed.py) submits one approval and one decline through
the Order API. Use `--port` to override 8100. Re-running the script returns
the same two order and payment IDs. It never clears existing rows. If the
first call times out, wait for readiness and repeat the script with the same
keys. PAYMENT_TIMEOUT_SECONDS defaults to 3 per network operation. Use a
value up to 30 if local startup is slow and recreate the Order container.

- `/health` is liveness only. `/ready` checks access to the required tables.
  Order also calls Payment readiness. Required dependency failures return 503.
- Redis is optional at runtime. An outage reports degraded cache readiness
  with HTTP 200 when the required dependencies still work. Configure the
  cache password even when testing an unavailable Redis server.
- The counts route reports `X-Cache` as `miss`, `hit` or `bypass`. The TTL
  defaults to 30 seconds, configurable via `RX_CACHE_TTL` from 1 to 3600.
  Use individual order lookups for authoritative state.

## Safe retries and reconciliation

Both POST endpoints accept an optional `Idempotency-Key` header of 1 to
128 ASCII letters, digits, periods, underscores, colons or dashes. Use a
fresh opaque UUID per logical request and keep the payload unchanged.
Keys are scoped to the service. Without the header, the order UUID is used.
Without an explicit order ID, a supplied key yields a stable UUID. Omitting
both creates a new order each time and prevents reliable retries after
a lost response. Only use synthetic identifiers.

```powershell
$id = [guid]::NewGuid().ToString()
$key = @{ "Idempotency-Key" = [guid]::NewGuid().ToString() }
$body = @{order_id=$id; amount_paise=12500} | ConvertTo-Json
$orders = 'http://127.0.0.1:8100/orders'
Invoke-RestMethod -Method Post -Uri $orders -ContentType application/json -Headers $key -Body $body
Invoke-RestMethod "$orders/$id"
Invoke-RestMethod -Method Post -Uri "$orders/$id/reconcile"
```

The first successful creation returns 201. A confirmed replay returns 200.
A decline returns 402, and changing an existing key's order or payload
returns 409. Validation failures return 422. For 502, 503 or 504, inspect
the order after restoring connectivity. Reconcile a pending or uncertain
order to retry the original Payment operation. A terminal order returns
its stored outcome. If there is no order, replay the original POST with
the same key. Never change the key to resolve an uncertain outcome.

Recovery is caller-driven. There is no background job. The
[ER diagram and transaction notes](../architecture/database.md) explain
how a committed payment survives a lost response.

## Test isolation

Run `.\.venv\Scripts\python.exe -m pytest -q` with access to the local
Docker engine. Pytest starts a random project using
[compose.test.yaml](../../compose.test.yaml), fresh passwords, dynamically
assigned loopback ports, a memory-backed `resolveai_x_test` cluster and
an independent Redis instance. It applies Alembic and checks the schema
before the tests. Teardown removes only the temporary project and its
volumes. On a low-memory laptop, stop the development stack first if needed.
