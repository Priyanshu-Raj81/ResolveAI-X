# Phase 4 · Dependency graph and retrieval

Use Windows PowerShell from the project root with Python 3.12. The optional
knowledge dependencies are installed by requirements-dev.txt. The checkout
image does not contain the local embedding model or runbooks.

## Graph API

Start the [Phase 3 overlay](phase_03.md) after rebuilding the Control service.
On this workspace the last run used GRAFANA_PORT=13000 and PROM_PORT=19090.
Keep those overrides if the defaults are occupied.

```powershell
$env:GRAFANA_PORT = "13000"
$env:PROM_PORT = "19090"
.\.venv\Scripts\python.exe scripts/init_monitoring.py
docker compose -f compose.yaml -f compose.monitoring.yaml up -d --build
Invoke-RestMethod 'http://127.0.0.1:8102/dependencies?focus=postgresql' | ConvertTo-Json -Depth 8
```

Submit a synthetic checkout and wait for export. Use its X-Trace-ID as the
optional trace_id parameter. Without a trace ID, the API samples up to 30
traces for each of Order, Payment and Control over one hour and deduplicates
them. For alert comparison use focus=order and the incident_id of an Order
incident from GET /incidents. Scope is the latest 100 journal entries.
RX_JAEGER_URL defaults to http://127.0.0.1:16686 for a host process. Compose
selects the internal Jaeger address. An unavailable source returns 503 and a
missing trace returns 404. An empty recent sample has zero observed links.

## Install and query the knowledge base

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m knowledge.prepare
docker compose -f compose.knowledge.yaml up -d --wait
.\.venv\Scripts\python.exe -m knowledge index
.\.venv\Scripts\python.exe -m knowledge search "PostgreSQL pool is full" --mode hybrid -k 3
.\.venv\Scripts\python.exe -m knowledge search "redis ping" --service redis --mode keyword
.\.venv\Scripts\python.exe -m knowledge search "slow checkout" --incident high-latency --mode semantic
.\.venv\Scripts\python.exe -m knowledge evaluate -k 3
```

Only preparation downloads the [pinned public model](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41).
It verifies SHA-256 and creates a local random password. Keep .rx-knowledge
private and paired with its volume. No document is sent to the model host.
The database listens on 127.0.0.1 port 55434. Set RX_KB_PORT in the same shell
before both Compose and Python commands to change it.

The index command creates the vector extension, tables and full-text index.
Follow the [sample runbook](../../runbooks/database-pool.md) for new material.
Use a matching filename and incident type, a service label and an increasing
integer document version. Keep all seven headings. Run index again after edits.
A citation is a current Markdown section link. Use the result version and
stored excerpt to interpret a historical revision.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
docker compose -f compose.knowledge.yaml down
```

The full suite uses an isolated Compose PostgreSQL image with pgvector and
a disposable Redis service. To run Phase 4 alone against the prepared local
knowledge DB, use the following command. Database tests create a randomized
schema and roll back the entire transaction.

```powershell
.\.venv\Scripts\python.exe -m pytest -q --confcutdir=tests/phase4 tests/phase4
```

## Optional Windows verification without Docker

Use this only for a new disposable cluster when Docker is unavailable.
Run the dependency install and model preparation above first. This uses the
[pgserver Windows wheel](https://pypi.org/project/pgserver/0.1.4/) in the
virtual environment. Choose a free port and keep this PowerShell session
open until shutdown. The generated directory is separate from checkout and
the Compose knowledge volume.

```powershell
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: pgserver==0.1.4
$bin = (Resolve-Path .venv\Lib\site-packages\pgserver\pginstall\bin).Path
$data = Join-Path $env:TEMP ("resolveai-x-knowledge-" + [guid]::NewGuid())
$secret = (Resolve-Path .rx-knowledge\password).Path
$env:RX_KB_PORT = "55439"
& "$bin\initdb.exe" -D $data -E UTF8 --locale=C -U rx_knowledge --auth=scram-sha-256 --pwfile=$secret
if ($LASTEXITCODE) { throw "Initialization failed" }
& "$bin\pg_ctl.exe" -D $data -o "-h 127.0.0.1 -p $env:RX_KB_PORT -c shared_buffers=16MB" -l "$data\db.log" -w start
if ($LASTEXITCODE) { throw "Startup failed" }
$oldPassword = $env:PGPASSWORD
try {
    $env:PGPASSWORD = [IO.File]::ReadAllText($secret)
    & "$bin\createdb.exe" -h 127.0.0.1 -p $env:RX_KB_PORT -U rx_knowledge resolveai_x_knowledge
} finally {
    $env:PGPASSWORD = $oldPassword
}
.\.venv\Scripts\python.exe -m knowledge index
.\.venv\Scripts\python.exe -m knowledge evaluate
```

Stop that instance after verification with
`& "$bin\pg_ctl.exe" -D $data -m fast -w stop`. Close the shell before
returning to Compose so that port overrides do not carry over.

## Benchmark and verification

[Query labels](../../knowledge/queries.json) and [recorded rankings](phase_04_results.json)
use the same order. Precision divides relevant hits by K even for short lists.
Recall divides by the number of relevant documents. Reciprocal rank uses
the first relevant result within K. Average these over the 12 answerable
queries and score the two negative controls separately. Latency includes
embedding, database search and ranking after one warmup, excluding model
loading. Timings are single-run measurements on this machine.

| Search | Precision@3 | Recall@3 | MRR@3 | Correct abstentions | Mean ms | Median ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Semantic | 0.3889 | 1.0000 | 1.0000 | 2/2 | 20.21 | 19.39 |
| Hybrid | 0.3889 | 1.0000 | 0.9583 | 2/2 | 16.92 | 16.12 |

There are 14 positive labels across 36 slots, so 0.3889 is the maximum
precision at three for these labels. Hybrid placed Payment failure ahead of
configuration for the rejected timeout query. This small set is a regression
baseline. Do not infer that either strategy is always faster or more accurate.

On 2027-01-02 Docker Desktop returned HTTP 500. The local verification used
a fresh portable PostgreSQL 16.2 cluster with pgvector 0.6.2. Ten documents
produced 70 passages. A repeat index inserted zero documents. Both evaluation
and versioning checks used isolated rolled-back schemas.

A separate smoke test sent synthetic checkout spans directly via OTLP to
temporary loopback Jaeger 1.68.0. The FastAPI services communicated through
ASGI transport with a TCP Redis test double and real PostgreSQL. Trace
6e14e82a0b860bf4ba9288ebec931705 returned the Order to Payment link,
both PostgreSQL links and Order to Redis. The PostgreSQL blast radius
included Order and Payment. Recent-trace mode also found Control to SQLite.
The running Docker overlay and a live Redis server were unavailable for this
verification. See [architecture and limitations](../architecture/phase_04.md).

The Phase 4-only command passed all eight tests. A supplemental run used
`pytest.main(["--noconftest", "-q", "--tb=short", "--durations=4"])` with
manually provisioned disposable checkout roles, Alembic migrations and
a loopback FakeRedis server. All 82 tests passed in 62.18 seconds with
102 third-party deprecation warnings. This fallback does not verify the
Docker lifecycle or Redis server interoperability.
