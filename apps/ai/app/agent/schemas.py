from datetime import date
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, Field, StrictBool, StringConstraints


class StartOrderRunRequest(BaseModel):
    restaurant_id: UUID
    as_of: date | None = None
    coverage_days: int = Field(default=7, ge=1, le=30)
    window_days: int = Field(default=28, ge=7, le=90)
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")] = "EUR"


class DecisionRequest(BaseModel):
    approved: StrictBool


class OrderRunResponse(BaseModel):
    thread_id: str
    status: str                     # awaiting_approval / nothing_to_order / needs_attention / approved / rejected
    drafts: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    unorderable: list[str] = []
