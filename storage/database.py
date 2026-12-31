"""Each process owns a bounded SQLAlchemy pool and short-lived sessions."""

import logging
from typing import Literal

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, create_engine, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from storage.models import Base


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="RX_", extra="ignore", hide_input_in_errors=True
    )
    db_host: str = "127.0.0.1"
    db_port: int = 55432
    db_connect_timeout: int = Field(default=8, ge=2, le=30)
    db_name: Literal["resolveai_x_db", "resolveai_x_test"] = "resolveai_x_db"
    admin_password: SecretStr | None = None
    order_password: SecretStr | None = None
    payment_password: SecretStr | None = None
    redis_host: str = "127.0.0.1"
    redis_port: int = 56379
    redis_password: SecretStr | None = None
    cache_ttl: int = Field(default=30, ge=1, le=3600)

    def password(self, role: Literal["order", "payment", "admin", "redis"]) -> str:
        passwords = {
            "order": self.order_password,
            "payment": self.payment_password,
            "admin": self.admin_password,
            "redis": self.redis_password,
        }
        password = passwords[role]
        if not password:
            raise ValueError(f"Missing RX_{role.upper()}_PASSWORD")
        return password.get_secret_value()


class Database:
    def __init__(
        self, settings: Settings, role: Literal["order", "payment", "admin"]
    ) -> None:
        url = URL.create(
            "postgresql+psycopg",
            username=f"rx_{role}",
            password=settings.password(role),
            host=settings.db_host,
            port=settings.db_port,
            database=settings.db_name,
        )
        self.engine = create_engine(
            url,
            pool_pre_ping=True,
            pool_size=4,
            max_overflow=2,
            pool_timeout=8,
            connect_args={
                "connect_timeout": settings.db_connect_timeout,
                "options": "-c statement_timeout=10000",
            },
            hide_parameters=True,
        )
        self.sessions = sessionmaker(self.engine, expire_on_commit=False)

    def ready(self, *models: type[Base]) -> bool:
        """Check table access with the service role without fetching records."""
        try:
            with self.sessions() as session:
                for model in models:
                    session.execute(select(model).limit(0))
        except SQLAlchemyError:
            return False
        return True

    def close(self) -> None:
        self.engine.dispose()


async def database_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    # Keep credentials, SQL text and user input out of logs.
    cause = getattr(exc, "orig", exc)
    logging.getLogger("uvicorn.error.database").error(
        "Transaction failed category=%s sqlstate=%s",
        type(cause).__name__,
        getattr(cause, "sqlstate", None),
    )
    return JSONResponse(
        status_code=503,
        content={
            "detail": "Database unavailable. Retry with the same order ID or key."
        },
    )
