from typing import Literal

from pydantic import BaseModel, Field


IncidentStatus = Literal[
    "open",
    "acknowledged",
    "in_progress",
    "resolved",
]


class IncidentStatusUpdate(BaseModel):
    status: IncidentStatus
    operator_note: str | None = Field(
        default=None,
        max_length=2000,
    )
