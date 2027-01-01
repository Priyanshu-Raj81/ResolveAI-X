"""Manual spans deliberately exclude headers, query strings, SQL and exception text."""

import os
from contextlib import contextmanager
from contextvars import ContextVar

import httpx
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import SpanKind, StatusCode
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

request_id = ContextVar("request_id", default="")
current_tracer = ContextVar("current_tracer", default=None)
propagator = TraceContextTextMapPropagator()


def provider_for(service: str) -> TracerProvider:
    provider = TracerProvider(
        resource=Resource({"service.name": service}), shutdown_on_exit=False
    )
    endpoint = os.getenv("RX_OTLP_TRACES_URL")
    if endpoint:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )

        exporter = OTLPSpanExporter(endpoint=endpoint, timeout=3)
        provider.add_span_processor(
            BatchSpanProcessor(exporter, schedule_delay_millis=500, max_queue_size=512)
        )
    return provider


@contextmanager
def dependency_span(operation: str):
    tracer = current_tracer.get()
    if tracer is None:
        yield None
        return
    with tracer.start_as_current_span(
        operation,
        kind=SpanKind.CLIENT,
        record_exception=False,
        set_status_on_exception=False,
    ) as span:
        try:
            yield span
        except Exception:
            span.set_status(StatusCode.ERROR)
            raise


async def call_payment(
    client: httpx.AsyncClient, method: str, path: str, **kwargs
) -> httpx.Response:
    with dependency_span(f"payment {method} {path}") as span:
        headers = {}
        if span is not None:
            propagator.inject(headers)
            headers["x-request-id"] = request_id.get()
        reply = await client.request(method, path, headers=headers, **kwargs)
        if span is not None:
            span.set_attribute("http.response.status_code", reply.status_code)
            if reply.status_code >= 500:
                span.set_status(StatusCode.ERROR)
        return reply
