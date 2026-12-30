# ResolveAI-X

ResolveAI-X is a student project for investigating IT incidents. Phase 1
provides a working synthetic checkout for future monitoring experiments.
The Order API calls the Payment API over HTTP and confirms an order only
after checking the reply. No real payment provider, customer data, database,
cache or AI agent is involved.

## Run locally with Docker Compose

From the repository root in Windows PowerShell, with Docker Desktop running:

```powershell
docker compose up --build -d --wait
docker compose ps
```

Open [Test checkout](http://127.0.0.1:8100/). Submit **12500** paise
(INR 125.00) with **Approve payment**. Look for HTTP 201, a confirmed order
and a paid payment with IDs. Select **Decline payment** for HTTP 402. Both
results demonstrate a round trip through the two services.

- [Order API docs](http://127.0.0.1:8100/docs) and [health](http://127.0.0.1:8100/health)
- [Payment API docs](http://127.0.0.1:8101/docs) and [health](http://127.0.0.1:8101/health)

Stop the project with `docker compose down`. The demo keeps recent payment
results in memory only. Never enter real financial details.

## Run locally with Python 3.12

Use this option with the Compose stack stopped. In a fresh checkout with a
registered Python 3.12, run `py -3.12 -m venv .venv` once. The prepared
workspace already has this environment. In VS Code select
`.venv\Scripts\python.exe` as the interpreter.

In PowerShell terminal 1, from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn payment_service.main:app --host 127.0.0.1 --port 8101
```

In terminal 2, from the same directory:

```powershell
$env:PAYMENT_SERVICE_URL = "http://127.0.0.1:8101"
$env:PAYMENT_TIMEOUT_SECONDS = "3"
.\.venv\Scripts\python.exe -m uvicorn order_service.main:app --host 127.0.0.1 --port 8100
```

Open the checkout link above. Press **Ctrl+C** in each terminal to stop.
See the [Phase 1 guide](docs/development/phase_01.md) for the local Python
fallback, settings, retry rules, examples and error codes.

## Verify

The tests start their own loopback servers on free ports. Running the Compose
stack is optional for these checks.

```powershell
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
