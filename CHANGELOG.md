# Changelog

## 2026-12-30 | Phase 1 | 0.1.0

- Added FastAPI Order and Payment services for synthetic checkout with
  integer paise, simulated declines and bounded in-memory retry handling.
- Added HTTPX communication, timeouts, response validation and controlled
  errors. Documented the error format in both OpenAPI schemas.
- Added a local checkout page, localhost-only Docker Compose setup,
  health checks and Windows PowerShell instructions.
- Added 46 isolated tests and two loopback HTTP tests. Verified both
  containers and submitted a synthetic order in Chrome.
- Deferred database and cache work to keep Phase 1 limited to the two APIs.

## 2026-12-30 | Phase 0

- Initialized a local Git repository and documented the project scope,
  architecture, phased milestones and acceptance criteria.
- Added contributor instructions, setup instructions and an environment
  template with no credentials.
- Separated runtime and development requirements and configured Ruff for
  Python 3.12. Excluded local runtimes, secrets and caches from Git.
- Added a status record for environment checks and the Phase 1 handoff.
