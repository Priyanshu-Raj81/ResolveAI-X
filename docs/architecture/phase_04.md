# Evidence and technical knowledge

```mermaid
flowchart LR
    Order -->|HTTP| Payment
    Order -->|transaction| PostgreSQL
    Payment -->|transaction| PostgreSQL
    Order -->|cache| Redis
    Control --> SQLite
    Order & Payment & Control -. OTLP .-> Collector
    Collector -.-> Jaeger
    Control -->|recent or selected trace| Jaeger
    Jaeger -->|allowlisted spans| Graph[NetworkX DiGraph]
    SQLite -->|alert onset| Graph
    Graph --> API[GET /dependencies]
```

A solid checkout arrow denotes a caller depending on a callee. The graph
reads Jaeger process identities, CHILD_OF references and known client span
names. SQL and Redis calls do not require a separate server span. Each trace
contributes at most once per directed edge. The API returns opaque trace IDs,
node types and counts, never raw span tags or SQL. Configured monitoring links
have separate evidence labels and do not contribute to business impact.

Reverse breadth-first traversal measures minimum caller hops. Forward
depth-first traversal enumerates reachable dependencies. Candidate blast
radius counts unique upstream application services, including the focus if
it is a service. Redis is optional for checkout, so exposure does not imply
an outage. Shared dependencies list observed direct callers. Alert comparisons
also intersect transitive descendants.

The selected journal incident is time zero. A negative onset delta indicates
an earlier alert. The five-minute proximity flag is descriptive. A disconnected
job can be flagged as possibly unrelated. Missing job coverage returns unknown.
The graph samples recent traces, which may differ from the topology when a
historical incident occurred. Timing and connectivity alone cannot identify
the root cause. A missing dependency, stale trace or empty sample can
underestimate impact.

## Local runbook retrieval

```mermaid
flowchart TD
    Files[Reviewed Markdown] --> Loader[Validate metadata and sections]
    Loader --> Chunks[Anchored passages]
    Chunks --> Encoder[Local MiniLM]
    Encoder --> Vectors[(pgvector)]
    Chunks --> Lexical[(PostgreSQL tsvector)]
    Question[Local query] --> Encoder
    Question --> Lexical
    Vectors --> Cosine[Cosine similarity]
    Lexical --> Rank[Full-text rank]
    Cosine & Rank --> Fusion[Reciprocal rank fusion]
    Fusion --> Evidence[Versioned excerpts and citations or no match]
```

The knowledge database is a separate localhost PostgreSQL instance. The index
never connects to the checkout database at runtime. A per-incident transaction
lock serializes writers. A primary key on incident and version prevents
duplicate publications. Equal content, model revision and version are a no-op.
Edits require a higher version. Old text and vectors are retained. Indexing
failure rolls back the new revision. Only the latest revision participates in
search, even when filtering by service. Removing a file does not delete its
history or retire its latest revision.

Passages follow the seven named headings. Long sections split at 90 words
with 15 words of overlap. MiniLM rejects input over 256 tokens. Shorten or
split a dense section before reindexing. Only reviewed documents belong here.
Keep credentials, raw alerts and personal data out of runbooks and queries.

This implementation uses the Sentence Transformers all-MiniLM-L6-v2 model
with its quantized ONNX export, attention-masked mean pooling and unit-length
384-dimensional embeddings. There is no remote inference, model code execution
or generative agent. Direct Python and Psycopg calls keep the small pipeline
inspectable without an orchestration framework.

Semantic search uses exact cosine similarity above 0.35. English full-text
search ranks matching terms with extra title weight. Hybrid search combines
up to 20 sections per list with reciprocal rank contributions of
1 / (10 + rank). It returns the top distinct runbooks, one excerpt per book,
with version, section link and ranking evidence. These scores are ranks,
not probabilities. Generic words may still create weak keyword matches.
The small benchmark does not establish out-of-domain safety.
