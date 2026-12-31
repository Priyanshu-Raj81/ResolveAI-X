# Phase 1 | Synthetic checkout

> Historical guide for version 0.1.0. Follow the [Phase 2 guide](phase_02.md)
> for current setup, persistent retries and tests.

## What runs

```text
Browser or API client
    POST /orders  ->  Order (8100)
                       POST /payments  ->  Payment (8101)
                       validate reply  <-  simulated result
    order result  <-
```

[checkout.py](../../checkout.py) defines the shared Pydantic models.
[Order](../../order_service/main.py) serves the temporary
[checkout page](../../order_service/checkout.html) at `/` and keeps one
HTTPX asynchronous client open for the application's lifetime.
[Payment](../../payment_service/main.py) creates synthetic payment IDs
and returns a deterministic approval or decline for the chosen scenario.
The browser only calls Order. No cross-origin browser access is required.

Both services expose `GET /health`, `/docs` and `/openapi.json`. Health
describes the local process. A healthy Order process can still have a failed
payment dependency. A successful checkout verifies the full path.

## Windows PowerShell setup

Choose **one** startup method from the [README](../../README.md). Run from
the repository root. If `py -3.12` is unavailable on a fresh machine with
`uv`, install the interpreter locally and create the environment once:

```powershell
uv --no-cache python install 3.12 --install-dir .python-runtime --no-bin --no-registry
$python = Get-ChildItem '.python-runtime\cpython-3.12.*\python.exe' | Select-Object -First 1
& $python.FullName -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Keep `.python-runtime` while the environment depends on it. No activation
or system PATH change is needed.

| Setting | Default | Use |
| --- | --- | --- |
| PAYMENT_SERVICE_URL | http://127.0.0.1:8101 | Native Order service base URL for the local simulator |
| PAYMENT_TIMEOUT_SECONDS | 3 | Positive timeout up to 30 seconds for each HTTPX network operation |
| ORDER_PORT | 8100 | Compose host port for Order |
| PAYMENT_PORT | 8101 | Compose host port for Payment |

Native Python reads process variables. Set them with `$env:NAME = "value"`
before startup. Change the Uvicorn `--port` argument for native host ports.
Compose reads an optional root `.env` based on [.env.example](../../.env.example).
The internal URL stays `http://payment:8000` even when the host port changes.
Restart after configuration changes. Use only the local simulator.

## Exercise the APIs

In a separate PowerShell terminal with both services running:

```powershell
Invoke-RestMethod 'http://127.0.0.1:8101/health'
Invoke-RestMethod 'http://127.0.0.1:8100/health'
$body = @{ amount_paise = 12500; order_id = [guid]::NewGuid().ToString() } | ConvertTo-Json
$uri = 'http://127.0.0.1:8100/orders'
$first = Invoke-RestMethod -Method Post -Uri $uri -ContentType 'application/json' -Body $body
$first | ConvertTo-Json -Depth 4
$retry = Invoke-RestMethod -Method Post -Uri $uri -ContentType 'application/json' -Body $body
$first.payment.payment_id -eq $retry.payment.payment_id
```

The last line should print `True`. Both POST endpoints accept the same
JSON body. Only `amount_paise` is required, from 1 through 10,000,000.
Decimals, quoted numbers, booleans and unknown fields are rejected.
Omitting `order_id` generates a fresh UUID on every request. The optional
`scenario` defaults to `approve`. Try a decline from PowerShell with:

```powershell
'{"amount_paise":99,"scenario":"decline"}' | curl.exe -i -H "Content-Type: application/json" --data-binary "@-" http://127.0.0.1:8100/orders
```

| HTTP status | Meaning |
| --- | --- |
| 200 | Health response or replay of a successful payment |
| 201 | New synthetic payment or confirmed order |
| 402 | Simulated decline, including a repeat decline |
| 409 | Same order ID with a different amount or scenario |
| 422 | Invalid input, including missing amount |
| 502 | Unexpected status, malformed JSON, wrong content type or mismatched payment details |
| 503 | Payment cannot be reached or returned a gateway availability error |
| 504 | HTTPX timed out waiting for Payment |

A valid Order result includes `order_id`, `status` and a nested `payment`
with the same order ID, payment ID, integer paise and payment status.
Other failures use a short `detail` string. Order never forwards arbitrary
error content from Payment.

### Retry limits

Keep the same UUID and payload for a retry. Payment remembers the last
1,000 distinct IDs in insertion order in one worker. Eviction, restart or
another worker can produce a new result. This is a local demo without
durable storage. A timeout leaves the outcome unknown. The form reuses the
ID after a failed request until the input changes or the page reloads.

## Docker and troubleshooting

The [Dockerfile](../../Dockerfile) packages both modules with runtime
dependencies, running as a non-root user. [Compose](../../compose.yaml)
starts two containers on its project network. The service name `payment`
resolves to Payment's container. Each process listens on port 8000 inside
its own container. Published ports bind only to 127.0.0.1.

```powershell
docker compose config --quiet
docker compose up --build -d --wait
docker compose ps
docker compose logs --tail 20 order payment
docker compose down
```

Wait for both containers to become healthy before opening the page. For a
port conflict, override the host port in `.env` and use that port in the
browser. For a native 503, check Payment health and the configured URL.
Compare both logs by order ID. Never send credentials or real payment data.

## Test layers

Run `.\.venv\Scripts\python.exe -m pytest -q tests/test_services.py`
for isolated validation, replay and downstream failure cases. Run
`.\.venv\Scripts\python.exe -m pytest -q tests/test_live.py` for real loopback
HTTP and timeout checks. The latter uses temporary ports and shuts the test
servers down automatically.
