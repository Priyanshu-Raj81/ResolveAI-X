"""Simulate payment results without contacting a payment provider."""

import logging
from collections import OrderedDict
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Response
from fastapi.exceptions import RequestValidationError

from checkout import (
    VERSION,
    CheckoutRequest,
    ErrorResponse,
    Health,
    PaymentResult,
    invalid_request,
)

logger = logging.getLogger("uvicorn.error.payment")
HISTORY_LIMIT = 1000


def create_app() -> FastAPI:
    app = FastAPI(title="ResolveAI-X Payment", version=VERSION)
    app.add_exception_handler(RequestValidationError, invalid_request)
    history: OrderedDict[UUID, PaymentResult] = OrderedDict()

    @app.get("/health")
    async def health() -> Health:
        return Health(service="payment")

    @app.post(
        "/payments",
        status_code=201,
        responses={
            200: {"model": PaymentResult},
            402: {"model": PaymentResult},
            409: {"model": ErrorResponse, "description": "Order ID conflict"},
            422: {"model": ErrorResponse, "description": "Invalid request"},
        },
    )
    async def process_payment(
        order: CheckoutRequest, response: Response
    ) -> PaymentResult:
        """Keep recent retries consistent within this single-worker demo."""
        status = "paid" if order.scenario == "approve" else "declined"
        # No awaits between lookup and insert on the single event loop.
        result = history.get(order.order_id)
        if result is not None:
            if result.amount_paise != order.amount_paise or result.status != status:
                raise HTTPException(
                    409, "Order ID already used with different details."
                )
            response.status_code = 200
        else:
            result = PaymentResult(
                order_id=order.order_id,
                payment_id=uuid4(),
                amount_paise=order.amount_paise,
                status=status,
            )
            history[order.order_id] = result
            if len(history) > HISTORY_LIMIT:
                history.popitem(last=False)

        if result.status == "declined":
            response.status_code = 402
        logger.info("Synthetic payment order_id=%s status=%s", order.order_id, status)
        return result

    return app


app = create_app()
