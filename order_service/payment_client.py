"""HTTP calls from Order to the synthetic Payment service."""

import httpx
from fastapi import HTTPException
from pydantic import Field, HttpUrl, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from checkout import CheckoutRequest, PaymentResult
from observability.tracing import call_payment


class PaymentSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", env_prefix="PAYMENT_"
    )
    service_url: HttpUrl = "http://127.0.0.1:8101"
    timeout_seconds: float = Field(default=3, gt=0, le=30)


async def payment_is_ready(client: httpx.AsyncClient) -> bool:
    try:
        response = await call_payment(client, "GET", "/ready")
        if response.status_code != 200:
            return False
        body = response.json()
    except (httpx.RequestError, ValueError):
        return False
    return isinstance(body, dict) and body.get("status") == "ready"


async def request_payment(
    client: httpx.AsyncClient, order: CheckoutRequest
) -> tuple[int, PaymentResult]:
    """Map downstream failures to safe errors without forwarding response bodies."""
    try:
        response = await call_payment(
            client, "POST", "/payments", json=order.model_dump(mode="json")
        )
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "Payment service timed out.") from exc
    except httpx.RequestError as exc:
        raise HTTPException(503, "Payment service unavailable.") from exc

    status_code = response.status_code
    if status_code == 409:
        raise HTTPException(409, "Order ID already used with different details.")
    if status_code in (502, 503, 504):
        raise HTTPException(503, "Payment service unavailable.")
    if status_code not in (200, 201, 402):
        raise HTTPException(502, "Unexpected payment service status.")

    return status_code, validate_payment_response(response, order)


def validate_payment_response(
    response: httpx.Response, order: CheckoutRequest
) -> PaymentResult:
    """Require the body, HTTP status and requested simulation to agree."""
    invalid_response = HTTPException(502, "Invalid payment service response.")
    content_type = response.headers.get("content-type", "")
    media_type = content_type.partition(";")[0].strip().lower()
    if media_type != "application/json":
        raise invalid_response

    try:
        payment = PaymentResult.model_validate_json(response.content, strict=True)
    except ValidationError as exc:
        raise invalid_response from exc

    if payment.order_id != order.order_id or payment.amount_paise != order.amount_paise:
        raise invalid_response

    http_outcome = "declined" if response.status_code == 402 else "paid"
    if (
        payment.status != http_outcome
        or payment.status != order.expected_payment_status
    ):
        raise invalid_response
    return payment
