"""Calculate the four DORA delivery metrics from a list of deployments."""

from datetime import datetime
from statistics import median
from typing import Self

from pydantic import AwareDatetime, BaseModel, Field, model_validator


class Deployment(BaseModel):
    """One production deployment. Timestamps must carry a time zone."""

    committed_at: AwareDatetime
    deployed_at: AwareDatetime
    failed: bool = False
    restored_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def check_order(self) -> Self:
        if self.deployed_at < self.committed_at:
            raise ValueError("deployed_at is earlier than committed_at")
        if self.restored_at is not None:
            if not self.failed:
                raise ValueError("restored_at is only valid when failed is true")
            if self.restored_at < self.deployed_at:
                raise ValueError("restored_at is earlier than deployed_at")
        return self


class Report(BaseModel):
    deployments: int
    deployments_per_day: float
    median_lead_time_hours: float
    change_failure_rate: float = Field(description="Share of deployments that failed, 0 to 1")
    median_restore_hours: float | None = Field(
        description="Null when no failed deployment has been restored"
    )
    unresolved_failures: int


def _hours(start: datetime, end: datetime) -> float:
    return (end - start).total_seconds() / 3600


def calculate(deployments: list[Deployment], window_days: int) -> Report:
    if not deployments:
        raise ValueError("at least one deployment is needed")

    failures = [d for d in deployments if d.failed]
    restores = [_hours(d.deployed_at, d.restored_at) for d in failures if d.restored_at]

    return Report(
        deployments=len(deployments),
        deployments_per_day=round(len(deployments) / window_days, 3),
        median_lead_time_hours=round(
            median(_hours(d.committed_at, d.deployed_at) for d in deployments), 2
        ),
        change_failure_rate=round(len(failures) / len(deployments), 3),
        median_restore_hours=round(median(restores), 2) if restores else None,
        unresolved_failures=len(failures) - len(restores),
    )
