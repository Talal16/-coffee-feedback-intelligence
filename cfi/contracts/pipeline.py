"""Explicit handoff contracts between independent pipeline stages."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class PipelineStage(StrEnum):
    COLLECTION = "collection"
    QUALITY = "quality"
    ANALYSIS = "analysis"
    ACTION = "action"


class QualityDecision(StrEnum):
    ACCEPTED = "accepted"
    ACCEPTED_WITH_QUARANTINE = "accepted_with_quarantine"
    REJECTED = "rejected"


class QualityHandoff(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str = Field(min_length=1)
    collection_run_id: str = Field(min_length=1)
    accepted_record_ids: list[str]
    quarantined_record_ids: list[str]
    decision: QualityDecision
    quality_ruleset_version: str = Field(min_length=1)


class AnalysisRequest(BaseModel):
    """Analysis may start only from a quality-approved handoff."""

    model_config = ConfigDict(extra="forbid")

    tenant_id: str = Field(min_length=1)
    quality_handoff_id: str = Field(min_length=1)
    validated_record_ids: list[str] = Field(min_length=1)
    analysis_version: str = Field(min_length=1)
