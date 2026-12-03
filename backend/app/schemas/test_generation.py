from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TestGenerationRequest(BaseModel):
    __test__ = False

    impact_id: int = Field(..., description="A completed change-impact analysis.")
    target_ids: list[str] | None = Field(
        None, description="Candidate target ids to test; defaults to the most important few."
    )


class TestCandidatesResponse(BaseModel):
    impact_id: int
    head_sha: str
    base_sha: str | None
    candidates: list[dict[str, Any]]
    max_targets: int


class TestGenerationSummary(BaseModel):
    __test__ = False
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    impact_analysis_id: int
    head_sha: str
    base_sha: str | None
    target_ids: list[str] | None
    status: str
    stage: str | None
    progress: dict[str, Any] | None
    summary: dict[str, Any] | None
    failure_reason: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class TestGenerationQueuedResponse(TestGenerationSummary):
    reused: bool


class TestGenerationDetail(TestGenerationSummary):
    result: dict[str, Any] | None
