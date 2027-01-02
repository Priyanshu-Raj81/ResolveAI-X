# ResolveAI-X

**A Zero-Trust, Evidence-Driven and Risk-Aware Multi-Agent Platform for Autonomous IT Incident Resolution**

## Overview and problem

An order can time out because the payment service is slow, its database
connection pool is exhausted, or a network call failed. The same alert can
point to very different fixes. Restarting the first service that reports
an error can hide the original cause or interrupt healthy requests.

ResolveAI-X will investigate failures in a local, synthetic checkout system.
Its agents will collect evidence, compare causes and test a proposed change
in isolation. The goal is bounded autonomy. A separate policy component
will decide whether a specific action may run. Recovery must be measured
from the customer's order path as well as from service health.

Phase 2 adds persistent PostgreSQL storage, replay-safe checkout and Redis
operational counts to the Phase 1 APIs. See the [database diagram](docs/architecture/database.md)
and [project status](PROJECT_STATUS.md). Phase 3 adds [observability and a local
incident journal](docs/architecture/observability.md), deterministic diagnoses
and [disposable fault exercises](docs/development/phase_03.md). Phase 4 adds a
[trace-derived dependency graph and local knowledge base](docs/architecture/phase_04.md).
Agent workflows and automated remediation remain future work.

## Objectives and distinguishing features

- **Competing Root Cause Hypothesis Engine.** Record evidence for and against
  each plausible cause, with source, time, trace ID and uncertainties. Choose
  a read-only check that distinguishes alternatives, or abstain.
- **Service Dependency Graph.** Relate symptoms to upstream and downstream
  calls. Estimate which requests and services a change could affect.
- **Shadow Remediation Lab.** Compare a control run with a candidate change
  using the same synthetic workload. Capture failures, side effects and
  rollback results before requesting permission.
- **Risk-Aware Decision Engine.** Weigh evidence quality, impact, reversibility
  and lab results. Recommend abstention, review or a bounded action.
- **Independent Security Gateway.** Keep authority outside the agent graph.
  Tie approval, execution and audit entries to one immutable action request.
- **Outcome-driven memory.** Retain verified results and failed attempts with
  provenance. Treat retrieved material as advice that requires fresh evidence.
- **Reproducible evaluation.** Use ResolveBench for resolution quality and
  ResolveShield for policy enforcement. Include cases where stopping is correct.

## Proposed stack

| Area | Candidate technologies and purpose |
| --- | --- |
| Development | Python 3.12, pip, venv, Ruff and Git |
| Incident lab | FastAPI for Order and Payment, PostgreSQL for durable state, Redis for caching, Docker Compose for isolation |
| Observability | OpenTelemetry for correlated traces and logs, Prometheus for metrics, Grafana for inspection |
| Investigation | LangGraph for orchestration, a dependency graph derived from traces, retrieval-augmented generation (RAG) over curated runbooks and incident records |
| Control | Separate policy gateway and restricted worker, isolated Compose lab, append-only audit records |
| Operator experience | React with TypeScript for evidence review, approval and recovery history |
| Evaluation | Python tests, deterministic incident fixtures, ResolveBench and ResolveShield |

Phase 4 uses exact pgvector search and local MiniLM embeddings. Compare future changes against the labeled baseline. Default to local test doubles. Document major decisions when made.
See [development requirements](requirements-dev.txt) for the current tools.

## Target architecture

```mermaid
flowchart TD
    subgraph Sandbox[Local checkout sandbox]
        Order[Order service] --> Payment[Payment service]
        Order --> DB[(PostgreSQL)]
        Payment --> DB
        Order --> Cache[(Redis)]
    end
    Order --> Signals[Logs, metrics and distributed traces]
    Payment --> Signals
    Signals --> Detect[Incident detector]
    Signals --> Graph[Service dependency graph]
    Detect --> Agents[LangGraph investigation agents]
    Graph --> Agents
    KB[Runbooks and incident memory] --> RAG[Read-only retrieval]
    RAG --> Agents
    Agents --> Causes[Competing hypotheses]
    Causes --> Lab[Isolated shadow lab]
    Causes --> Risk[Risk-aware decision engine]
    Lab --> Risk
    Risk -->|proposal| Gate[Independent security gateway]
    Risk -->|abstain| UI[React operator dashboard]
    Gate -->|review request| UI
    UI -->|human decision| Gate
    Gate -->|authorized action only| Worker[Restricted executor]
    Worker -->|scoped change| Sandbox
    Worker --> Verify[Independent recovery verification]
    Signals --> Verify
    Verify -->|failed check or rollback request| Gate
    Verify -->|record outcome| KB
    Verify --> UI
    Gate --> Audit[Audit trail]
    Worker --> Audit
    Verify --> Audit
    Bench[ResolveBench] -.-> Sandbox
    Shield[ResolveShield] -.-> Gate
```

Arrows show data or requests. The lab receives sanitized fixtures and has
no path to change the checkout sandbox. Only the worker can apply approved
changes. The dashboard displays evidence and records decisions through the
gateway. It has no direct execution channel.

## Roadmap and phase acceptance criteria

Each phase ends with a reproducible check and a status update. Proceed only
when the next phase is requested.

| Phase | Deliverable | Evidence required to finish |
| --- | --- | --- |
| 0. Initialization | Local Git, Python environment, Ruff, plan and working agreements | Verify isolated Python and dependencies, check ignore rules and documentation, review and commit the intended files |
| 1. Checkout baseline | Local Order and Payment APIs, temporary checkout and Docker Compose | Place a synthetic order, retry with the same ID, exercise decline and validation, and verify controlled responses to failures, timeouts and invalid replies |
| 2. PostgreSQL and Redis | Service-owned records, migrations, idempotency and optional operational caching | Verify concurrent retries, reconciliation after a lost reply, rollback, readiness and cache fallback on disposable infrastructure |
| 3. Observability | Correlated logs, metrics, traces and detection | Inject a reversible payment delay, follow one order across services, detect the incident and observe the alert clear after reset |
| 4. Service dependency graph and RAG | NetworkX impact analysis and a versioned PostgreSQL runbook index | Verify directed traversal from traces, distinguish correlation from causation and compare semantic and hybrid search with citations and negative controls |
| 5. Experimentation | Isolated lab and risk decisions | Compare control and candidate runs, reject a harmful candidate and demonstrate that the original sandbox is unchanged |
| 6. Controlled action | Independent gateway, approval, restricted execution and audit | Deny missing, expired, changed and replayed requests. Execute a permitted action once and demonstrate authorized rollback |
| 7. Recovery and memory | Independent verifier and searchable outcome history | Check service and end-to-end signals over a defined window. Keep an incident open on regression and retrieve both failed and successful outcomes |
| 8. Dashboard | React incident timeline and approval interface | Trace a decision from alert through recovery and show that an unauthorized viewer cannot approve |
| 9. Evaluation | ResolveBench and ResolveShield reports | Replay versioned fixtures with known ground truth, publish per-case outcomes and compare with a fixed baseline |

## Security requirements

- Keep all experiments local and disposable. Separate project networks,
  volumes, credentials and service roles. Use synthetic payment data.
- Treat logs, retrieved text and model output as untrusted input. Validate
  typed requests independently. Never turn free text into shell commands.
- Default to denial. Check requester identity, target, action, parameters,
  limits, policy version and expiry. Reject stale or incomplete evidence.
  A model confidence score cannot grant authority.
- Start with human review for every state change. Require fresh approval for
  changed requests. Deny unsupported or irreversible actions even if requested.
  Consider automatic approval only for explicitly allowed low-risk cases after
  evaluation and a separate policy decision.
- Limit worker privileges, time, retries and concurrency. Stop on unexpected
  state. Predefine rollback and subject it to gateway authorization. Escalate
  if recovery cannot be verified.
- Keep secrets outside Git. Redact sensitive values before storage, indexing
  and display. Audit denials, approvals, execution and recovery by incident ID.

## End-to-end acceptance

Define each fixture's expected cause, permitted actions, recovery window and
success thresholds before running it. For a payment delay, compare order
success rate and p95 latency to the healthy baseline, check payment records
for duplicates, and require sustained recovery. A successful command alone
cannot close an incident.

ResolveBench will report correct diagnoses, verified recoveries, abstentions,
time to detection and time to recovery with case counts and a manual-runbook
baseline. ResolveShield will test policy boundaries with synthetic requests,
including conflicting runbook instructions, wrong targets and missing approvals.
Any unauthorized execution, missing decision record or false recovery in the
required suite blocks release. Preserve failed cases for regression testing.
