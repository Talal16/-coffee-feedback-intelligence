from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


IssueStatus = Literal["open", "in_progress", "blocked", "resolved", "closed"]
IssuePriority = Literal["low", "medium", "high", "critical"]


class CollectionStart(BaseModel):
    source_id: str = Field(min_length=1, max_length=100)
    connector_type: str = Field(min_length=1, max_length=80)
    permissions_verified: bool = False


class AnalysisOptions(BaseModel):
    confirm_external_processing: bool = False


class IssueCreate(BaseModel):
    title: str = Field(min_length=3, max_length=240)
    description: str = Field(default="", max_length=10000)
    priority: IssuePriority = "medium"
    owner: str | None = Field(default=None, max_length=160)
    due_at: datetime | None = None
    evidence_ids: list[str] = Field(default_factory=list, max_length=100)


class IssueUpdate(BaseModel):
    status: IssueStatus | None = None
    owner: str | None = Field(default=None, max_length=160)
    priority: IssuePriority | None = None
    due_at: datetime | None = None

    @field_validator("status", "priority", mode="before")
    @classmethod
    def reject_null_enums(cls, value):
        if value is None:
            raise ValueError("This field cannot be null")
        return value
