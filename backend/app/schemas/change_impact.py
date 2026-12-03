from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ChangeImpactRequest(BaseModel):
    head_sha: str = Field(..., description="Commit to analyse.")
    base_sha: str | None = Field(None, description="Commit to compare against; defaults to the head's parent.")
    force: bool = Field(False, description="Run again even if a finished analysis exists.")


class ChangeImpactSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    head_sha: str
    base_sha: str | None
    requested_base_sha: str | None
    source: str
    pull_request_number: int | None
    status: str
    stage: str | None
    summary: dict[str, Any] | None
    failure_reason: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class ChangeImpactQueuedResponse(ChangeImpactSummary):
    reused: bool


class ChangeImpactDetail(ChangeImpactSummary):
    result: dict[str, Any] | None
