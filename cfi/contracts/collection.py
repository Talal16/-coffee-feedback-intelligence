"""Contracts emitted by the collection stage; deliberately contain no analysis fields."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class CollectionStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


class AnalysisStatus(StrEnum):
    PENDING = "pending"


class CollectionManifest(BaseModel):
    """Auditable summary of an authorized source collection run."""

    model_config = ConfigDict(extra="forbid")

    tenant_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    connector_type: str = Field(min_length=1)
    collection_status: CollectionStatus
    records_collected: int = Field(ge=0)
    records_failed: int = Field(ge=0)
    period_from: datetime | None = None
    period_to: datetime | None = None
    permissions_verified: bool
    source_metadata_preserved: bool
    checkpoint: str | None = None
    next_sync_at: datetime | None = None
    analysis_status: AnalysisStatus = AnalysisStatus.PENDING
    run_id: str = Field(min_length=1)
