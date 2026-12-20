"""The structured record we want back for each support email."""
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

Category = Literal["billing", "shipping", "account", "technical", "other"]
Priority = Literal["low", "medium", "high", "urgent"]


class IntakeRecord(BaseModel):
    category: Category
    priority: Priority
    summary: str = Field(min_length=1, max_length=200)
    customer_reference: Optional[str] = Field(
        default=None,
        description="Customer ID or account number quoted in the email, or null if none.",
        max_length=50,
    )

    @field_validator("summary")
    @classmethod
    def strip_summary(cls, value: str) -> str:
        return value.strip()
