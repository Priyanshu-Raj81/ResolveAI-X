# Project status

**2026-12-30 | Phase 1 complete | Microservices and backend development**

## Delivered

- Local synthetic checkout with Order and Payment APIs, version 0.1.0.
  Source and tests committed in `21dce07`. See the [README](README.md)
  and [development guide](docs/development/phase_01.md) to run the demo.
- Strict integer paise, simulated approval and decline, bounded retry history,
  configurable HTTPX timeouts and validated downstream results.
- Temporary HTML interface, API docs, application logs and health endpoints.
  Docker Compose binds Order to 127.0.0.1:8100 and Payment to 127.0.0.1:8101.
- Updated [roadmap](PROJECT_PLAN.md) to reflect the requested phase boundary.
  PostgreSQL and Redis are deferred. No existing database was used.

## Files and environment

| Area | Files or versions |
| --- | --- |
| APIs | [Shared contracts](checkout.py), [Order](order_service/main.py), [Payment](payment_service/main.py), package initializers and [checkout](order_service/checkout.html) |
| Containers | [Dockerfile](Dockerfile), [Compose](compose.yaml), [.dockerignore](.dockerignore) |
| Configuration | [.env.example](.env.example), [.gitignore](.gitignore), [runtime](requirements.txt) and [development](requirements-dev.txt) dependencies |
| Tests | [Isolated cases](tests/test_services.py) and [loopback HTTP](tests/test_live.py) |
| Python | Project-local Python 3.12.12, pip 25.0.1, FastAPI 0.170.7, Pydantic 2.14.4, HTTPX 0.28.1, Uvicorn 0.58.0 |
| Tools | pytest 9.2.0, Ruff 0.17.8, Docker Engine 29.1.3 and Compose v5.0.0-desktop.1 |

## Verification

- `python -m pytest -q` in the project environment passed **48 tests**.
  The 46 isolated cases cover validation, downstream failures, response
  integrity, settings and replay. Two loopback tests start real Uvicorn
  servers for checkout and a stalled payment connection for HTTP 504.
- `pip check`, Ruff lint and formatting checks passed.
- Docker Compose configuration, build and startup passed. Both services
  became healthy. An early HTTP probe disconnected during startup. Repeating
  after the health checks passed verified both health endpoints, API docs,
  OpenAPI error schemas, checkout HTML, payment and order creation (201),
  identical replay (200), changed replay (409), decline (402) and validation
  failures (422). The PowerShell retry example returned the same payment ID.
- Chrome displayed INR 125.00 for 12500 paise. Submitting the form showed
  HTTP 201, a confirmed order and a paid payment response.
- HTTP 502 and 503 cases were simulated using isolated HTTPX transports.
  No production systems, real payment credentials or paid APIs were used.

## Limits and pending work

- Use the explicit virtual environment path on this Windows machine. Bare
  `python` previously resolved to a Store alias. Ports 8000 and 8001 were busy.
- One Payment worker retains 1,000 distinct order IDs in memory. Restart or
  eviction clears retry protection for affected IDs. There is no persistence.
- The laptop has about 7.7 GiB usable RAM. Stop the stack with
  `docker compose down` when idle. Leave unrelated containers untouched.
- The next planned milestone is observability and incident detection. It
  has not started. Persistence and caching await separate scope approval.
