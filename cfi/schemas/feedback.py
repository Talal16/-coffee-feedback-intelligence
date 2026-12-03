from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class FeedbackCreate(BaseModel):
    source: str = Field(min_length=1, max_length=80)
    external_id: str | None = Field(default=None, max_length=200)
    rating: int | None = Field(default=None, ge=1, le=5)
    text: str = Field(default="", max_length=10000)
    branch_id: str | None = None
    product_id: str | None = None
    customer_ref: str | None = None
    occurred_at: datetime | None = None
    raw_payload: dict = Field(default_factory=dict)


class FeedbackRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    source: str
    external_id: str | None
    rating: int | None
    text: str
    branch_id: str | None
    product_id: str | None
    occurred_at: datetime
    quality_status: str
