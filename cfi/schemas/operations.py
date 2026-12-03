from datetime import datetime
from pydantic import BaseModel, Field


class CollectionStart(BaseModel):
    source_id: str = Field(min_length=1, max_length=100)
    connector_type: str = Field(min_length=1, max_length=80)
    permissions_verified: bool = False


class AnalysisOptions(BaseModel):
    confirm_external_processing: bool = False


class IssueCreate(BaseModel):
    title: str = Field(min_length=3, max_length=240)
    description: str = ""
    priority: str = "medium"
    owner: str | None = None
    due_at: datetime | None = None
    evidence_ids: list[str] = Field(default_factory=list)


class IssueUpdate(BaseModel):
    status: str | None = None
    owner: str | None = None
    priority: str | None = None
    due_at: datetime | None = None
