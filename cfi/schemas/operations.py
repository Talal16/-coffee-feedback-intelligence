from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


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
    metric_name: str | None = Field(default=None, min_length=2, max_length=80)
    metric_direction: Literal["increase", "decrease"] | None = None
    baseline_value: float | None = None
    target_value: float | None = None

    @model_validator(mode="after")
    def validate_measurement(self):
        fields = (self.metric_name, self.metric_direction, self.baseline_value, self.target_value)
        if all(value is None for value in fields):
            return self
        if any(value is None for value in fields):
            raise ValueError("metric_name, metric_direction, baseline_value and target_value must be set together")
        if self.metric_direction == "increase" and not self.target_value > self.baseline_value:
            raise ValueError("For an increase, target_value must be greater than baseline_value")
        if self.metric_direction == "decrease" and not self.target_value < self.baseline_value:
            raise ValueError("For a decrease, target_value must be less than baseline_value")
        return self


class IssueUpdate(BaseModel):
    status: IssueStatus | None = None
    owner: str | None = Field(default=None, max_length=160)
    priority: IssuePriority | None = None
    due_at: datetime | None = None
    outcome_value: float | None = None
    outcome_note: str | None = Field(default=None, max_length=2000)

    @field_validator("status", "priority", mode="before")
    @classmethod
    def reject_null_enums(cls, value):
        if value is None:
            raise ValueError("This field cannot be null")
        return value
