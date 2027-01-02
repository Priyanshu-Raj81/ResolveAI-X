# ResolveAI-X

ResolveAI-X is a student project for investigating IT incidents. Phase 4
adds dependency analysis and local technical runbook search to the monitored checkout.
The Order API calls the Payment API over HTTP and confirms an order only
after checking the reply. PostgreSQL stores synthetic orders, payment results
and retry keys. Redis caches aggregate order counts. No real payment provider,
customer data or AI agent is involved.

## Dependency analysis and local retrieval

Follow the [Phase 4 guide](docs/development/phase_04.md) to start the
separate pgvector database, verify the local model, index ten runbooks
and reproduce the benchmark. The Control API exposes GET /dependencies.
The [architecture](docs/architecture/phase_04.md) explains how observed
calls, possible impact and source citations are represented.

## Monitoring and incidents

Follow the [Phase 3 PowerShell guide](docs/development/phase_03.md) for
the isolated six-fault demo, reset, cleanup and optional monitoring overlay.
The [architecture diagram](docs/architecture/observability.md) follows a
request from JSON logs and distributed traces to a persisted incident.
The regular checkout below runs independently of the lab.

## Run locally with Docker Compose

From the repository root in Windows PowerShell, with Docker Desktop running:

```powershell
if (-not (Test-Path .env)) { .\.venv\Scripts\python.exe scripts\init_env.py }
docker compose up --build -d --wait
docker compose ps
```

Open [Test checkout](http://127.0.0.1:8100/). Submit **12500** paise
(INR 125.00) with **Approve payment**. Look for HTTP 201, a confirmed order
and a paid payment with IDs. Select **Decline payment** for HTTP 402. Both
results demonstrate a round trip through the two services.

- [Order API docs](http://127.0.0.1:8100/docs) and [health](http://127.0.0.1:8100/health)
- [Payment API docs](http://127.0.0.1:8101/docs) and [health](http://127.0.0.1:8101/health)

Check [Order readiness](http://127.0.0.1:8100/ready),
[Payment readiness](http://127.0.0.1:8101/ready) and
[status counts](http://127.0.0.1:8100/operations/order-counts).
On a fresh checkout without a virtual environment, use
`py -3.12 scripts/init_env.py` once before Compose. The script needs only
Python. Keep the generated `.env` private and retain it with your local volume.

Stop with `docker compose down`. PostgreSQL keeps data in the project volume.
Never enter financial details. See the [Phase 2 guide](docs/development/phase_02.md)
for migrations, test data, idempotency and recovery.

## Run locally with Python 3.12

Stop the Compose API containers with `docker compose down` first. In a fresh checkout with a
registered Python 3.12, run `py -3.12 -m venv .venv` once. The prepared
workspace already has this environment. In VS Code select
`.venv\Scripts\python.exe` as the interpreter.

In PowerShell terminal 1, from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if (-not (Test-Path .env)) { .\.venv\Scripts\python.exe scripts\init_env.py }
docker compose up -d --wait db redis
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn payment_service.main:app --host 127.0.0.1 --port 8101
```

In terminal 2, from the same directory:

```powershell
$env:PAYMENT_SERVICE_URL = "http://127.0.0.1:8101"
$env:PAYMENT_TIMEOUT_SECONDS = "3"
.\.venv\Scripts\python.exe -m uvicorn order_service.main:app --host 127.0.0.1 --port 8100
```

Open the checkout link above. Press **Ctrl+C** in each terminal to stop.
Run `docker compose down` to stop the supporting containers. See the
[Phase 2 guide](docs/development/phase_02.md) for configuration.

## Verify

Start Docker Desktop first. Tests launch a temporary local PostgreSQL and
Redis project with fresh credentials and loopback ports. They work without
the development stack. Install requirements-dev.txt in the virtual environment
and prepare the local model once before running tests.

```powershell
.\.venv\Scripts\python.exe -m knowledge.prepare
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
```

## Project references

- [Project plan](PROJECT_PLAN.md) and [current status](PROJECT_STATUS.md)
- [Contributor instructions](AGENTS.md) and [changelog](CHANGELOG.md)
- [Configuration template](.env.example), [runtime dependencies](requirements.txt)
  and [development tools](requirements-dev.txt)
