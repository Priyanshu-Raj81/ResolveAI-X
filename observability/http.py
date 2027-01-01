"""Request correlation and low-cardinality, privacy-safe HTTP telemetry."""

import logging
import time
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from opentelemetry.trace import SpanKind, StatusCode

from observability.metrics import Metrics
from observability.privacy import IDENTIFIER, RequestLog, Service, error_category
from observability.tracing import current_tracer, propagator, provider_for, request_id


def instrument(app: FastAPI, service: Service) -> None:
    metrics = app.state.metrics = Metrics(service)
    provider = app.state.traces = provider_for(service)
    tracer = provider.get_tracer("resolveai-x")
    # The default access log includes raw URLs and client addresses.
    logging.getLogger("uvicorn.access").disabled = True

    @app.get("/metrics", include_in_schema=False)
    async def scrape():
        if service == "order":
            from order_service.payment_client import payment_is_ready

            metrics.payment.set(int(await payment_is_ready(app.state.payment_client)))
        return await run_in_threadpool(metrics.scrape, app.state)

    @app.middleware("http")
    async def observe(request: Request, call_next):
        if request.url.path == "/metrics":
            return await call_next(request)
        parent = {}
        correlation = uuid4().hex
        if service == "payment":
            parent["traceparent"] = request.headers.get("traceparent", "")
            incoming = request.headers.get("x-request-id", "")
            if parent["traceparent"] and IDENTIFIER.fullmatch(incoming):
                correlation = incoming
        started = time.perf_counter()
        metrics.active.inc()
        tracer_token = current_tracer.set(tracer)
        id_token = request_id.set(correlation)
        try:
            with tracer.start_as_current_span(
                "HTTP",
                context=propagator.extract(parent),
                kind=SpanKind.SERVER,
                record_exception=False,
                set_status_on_exception=False,
            ) as span:
                trace_id = format(span.get_span_context().trace_id, "032x")
                try:
                    response = await call_next(request)
                except Exception:
                    # Never pass raw exception strings into Uvicorn or the exporter.
                    response = JSONResponse(
                        {"detail": "Internal server error."}, status_code=500
                    )
                endpoint = getattr(request.scope.get("route"), "path", "unmatched")
                status = response.status_code
                duration = time.perf_counter() - started
                response.headers["X-Request-ID"] = correlation
                response.headers["X-Trace-ID"] = trace_id
                span.update_name(f"{service} {endpoint}")
                span.set_attributes(
                    {
                        "http.route": endpoint,
                        "http.response.status_code": status,
                        "request.id": correlation,
                    }
                )
                level = "INFO"
                if status >= 400:
                    metrics.failures.labels(endpoint).inc()
                    level = "WARNING"
                if status >= 500:
                    span.set_status(StatusCode.ERROR)
                    level = "ERROR"
                metrics.requests.labels(endpoint, str(status)).inc()
                metrics.latency.labels(endpoint).observe(duration)
                entry = RequestLog(
                    service=service,
                    level=level,
                    request_id=correlation,
                    trace_id=trace_id,
                    endpoint=endpoint,
                    status_code=status,
                    duration_ms=round(duration * 1000, 3),
                    error=error_category(status),
                )
                print(entry.model_dump_json(), flush=True)
                return response
        finally:
            metrics.active.dec()
            current_tracer.reset(tracer_token)
            request_id.reset(id_token)
