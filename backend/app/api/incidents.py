
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.incident import Incident


router = APIRouter(
    prefix="/incidents",
    tags=["Incidents"],
)

ACTIVE_STATUSES = (
    "open",
    "acknowledged",
    "in_progress",
)

VALID_TRANSITIONS = {
    "open": {"acknowledged", "resolved"},
    "acknowledged": {"in_progress", "resolved"},
    "in_progress": {"resolved"},
    "resolved": set(),
}


class IncidentStatusUpdate(BaseModel):
    status: Literal[
        "open",
        "acknowledged",
        "in_progress",
        "resolved",
    ]

    operator_note: str | None = Field(
        default=None,
        max_length=5000,
    )


@router.get("/")
def get_incidents(
    db: Session = Depends(get_db),
):
    """Return complete incident history, including resolved incidents."""
    return (
        db.query(Incident)
        .order_by(
            Incident.created_at.desc(),
            Incident.id.desc(),
        )
        .all()
    )


@router.get("/active")
def get_active_incidents(
    db: Session = Depends(get_db),
):
    """Return only incidents requiring operator attention."""
    return (
        db.query(Incident)
        .filter(Incident.status.in_(ACTIVE_STATUSES))
        .order_by(
            Incident.created_at.desc(),
            Incident.id.desc(),
        )
        .all()
    )


@router.get("/{incident_id}")
def get_incident(
    incident_id: int,
    db: Session = Depends(get_db),
):
    """Return one incident by ID."""
    incident = (
        db.query(Incident)
        .filter(Incident.id == incident_id)
        .first()
    )

    if incident is None:
        raise HTTPException(
            status_code=404,
            detail="Incident not found",
        )

    return incident


@router.patch("/{incident_id}/status")
def update_incident_status(
    incident_id: int,
    payload: IncidentStatusUpdate,
    db: Session = Depends(get_db),
):
    """Update an incident using validated operator status transitions."""
    incident = (
        db.query(Incident)
        .filter(Incident.id == incident_id)
        .first()
    )

    if incident is None:
        raise HTTPException(
            status_code=404,
            detail="Incident not found",
        )

    current_status = incident.status
    new_status = payload.status
    status_changed = new_status != current_status

    # Reject invalid transitions.
    if status_changed:
        allowed_transitions = VALID_TRANSITIONS.get(
            current_status,
            set(),
        )

        if new_status not in allowed_transitions:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Invalid incident transition: "
                    f"{current_status} -> {new_status}"
                ),
            )

    now = datetime.utcnow()

    # Update the operator note only when explicitly supplied.
    # An omitted note preserves the existing note.
    if payload.operator_note is not None:
        note = payload.operator_note.strip()
        incident.operator_note = note or None

    # Preserve the first acknowledgement timestamp.
    if (
        new_status == "acknowledged"
        and incident.acknowledged_at is None
    ):
        incident.acknowledged_at = now

    # Set resolution metadata only when entering resolved status.
    # Repeated requests for an already-resolved incident must not
    # overwrite its original resolution or recovery timestamps.
    if new_status == "resolved" and status_changed:
        incident.resolved_at = now
        incident.recovery_confirmed_at = None

    # Clear a previous resolution timestamp only when a valid
    # transition moves the incident to another active status.
    elif status_changed:
        incident.resolved_at = None

    incident.status = new_status

    try:
        db.commit()
        db.refresh(incident)

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Incident updated successfully",
        "incident": incident,
    }
