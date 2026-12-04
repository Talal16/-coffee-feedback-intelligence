from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator


ConsentStatus = Literal["unknown", "granted", "withdrawn"]
OrderStatus = Literal["completed", "refunded", "cancelled", "pending"]


class CustomerCreate(BaseModel):
    external_ref: str = Field(min_length=1, max_length=160)
    display_name: str | None = Field(default=None, max_length=160)
    contact_hash: str | None = Field(default=None, min_length=64, max_length=64)
    consent_status: ConsentStatus = "unknown"

    @field_validator("external_ref")
    @classmethod
    def trim_external_ref(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("external_ref cannot be blank")
        return value


class CustomerConsentUpdate(BaseModel):
    consent_status: Literal["granted", "withdrawn"]


class OrderItemCreate(BaseModel):
    product_id: str | None = Field(default=None, max_length=100)
    product_name: str = Field(min_length=1, max_length=160)
    quantity: Decimal = Field(gt=0, max_digits=10, decimal_places=3)
    unit_price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)


class OrderCreate(BaseModel):
    external_id: str = Field(min_length=1, max_length=160)
    branch_id: str | None = Field(default=None, max_length=100)
    customer_id: str | None = None
    status: OrderStatus = "completed"
    currency: str = Field(default="EGP", min_length=3, max_length=3)
    occurred_at: datetime | None = None
    items: list[OrderItemCreate] = Field(min_length=1, max_length=100)

    @field_validator("external_id")
    @classmethod
    def trim_external_id(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("external_id cannot be blank")
        return value

    @field_validator("currency")
    @classmethod
    def uppercase_currency(cls, value):
        value = value.upper()
        if not value.isalpha():
            raise ValueError("currency must be a 3-letter code")
        return value
