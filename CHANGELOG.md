# Changelog

## 2027-01-02 | Phase 4 | 0.4.0

- Add a directed NetworkX graph API to Control using Jaeger evidence,
  upstream impact, common dependencies and relative alert onsets.
- Add ten versioned runbooks and local retrieval with Sentence Transformers,
  pgvector, full-text ranking, metadata filters and section citations.
- Add labeled retrieval evaluation, a separate knowledge database and
  tests covering version history, atomic publication, graph and search.

## 2027-01-01 | Phase 3 | 0.3.0

- Correlate checkout logs, metrics, HTTP calls, PostgreSQL and Redis spans.
- Provision Grafana dashboards, Prometheus rules, Alertmanager and Jaeger.
- Add filtered incident ingestion, diagnosis, status and timeline APIs with
  an independent SQLite journal. Preserve checkout schemas and business data.
- Add six disposable lab fixtures and automatic recovery checks.

## 2026-12-31 | Phase 2 readability review

- Separated Payment HTTP calls and response validation from Order routes.
  Made replay, duplicate checks and cache validation easier to follow.
- Shared the in-process HTTP test client and added nine regression cases.
  Both API schemas and the database migration remain unchanged.

## 2026-12-31 | Phase 2 | 0.2.0

- Added dedicated PostgreSQL and Redis containers, Alembic migrations,
  separate database roles and generated local credentials.
- Replaced the bounded payment history with persistent orders, payment
  records and retry keys. Added order lookup and explicit reconciliation.
- Added dependency readiness and expiring Redis status counts with a
  PostgreSQL fallback.
- Added disposable integration infrastructure, concurrent duplicate and
  partial failure tests, a repeatable synthetic seed and database runbook.
- Verified the migration, both readiness endpoints, live reconciliation after
  a timeout and a final 60-test run against disposable storage.
- Inserted persistence as Phase 2 in the roadmap. Observability follows in
  Phase 3.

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
