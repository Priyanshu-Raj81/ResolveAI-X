"""Redact by omission. Free text, arbitrary labels and URLs never enter storage."""

from datetime import UTC
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, FiniteFloat, field_validator

from control.diagnosis import RULES, diagnose
from observability.privacy import Service


class Labels(BaseModel):
    job: Service
    alertname: str

    @field_validator("alertname")
    @classmethod
    def known_rule(cls, value: str) -> str:
        if value not in RULES:
            raise ValueError("Unknown rule")
        return value


class Measurements(BaseModel):
    observed: FiniteFloat = Field(ge=0, le=1000000)


class Alert(BaseModel):
    labels: Labels
    annotations: Measurements
    status: Literal["firing", "resolved"]
    startsAt: AwareDatetime

    def sanitized(self) -> dict:
        name = self.labels.alertname
        value = self.annotations.observed
        return {
            "service": self.labels.job,
            "name": name,
            "started": self.startsAt.astimezone(UTC).isoformat(),
            "observed": value,
            **diagnose(name, value),
        }


class Notification(BaseModel):
    alerts: list[Alert] = Field(min_length=1, max_length=100)
