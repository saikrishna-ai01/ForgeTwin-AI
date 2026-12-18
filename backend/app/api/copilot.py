from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.copilot_service import CopilotService
from app.api.energy import get_energy_analytics
from app.core.database import get_db
from app.models.incident import Incident
from app.models.machine import Machine
from app.models.telemetry import Telemetry
from app.services.anomaly_service import analyze_machine_anomaly
from app.services.machine_health import evaluate_machine_health
from app.services.maintenance_service import assess_machine_maintenance


router = APIRouter(
    prefix="/copilot",
    tags=["AI Operations Copilot"],
)


class CopilotRequest(BaseModel):
    machine_id: int = Field(
        ...,
        description="Machine ID to analyze and use as the selected-machine context.",
    )
    question: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Operator question.",
    )


copilot_service = CopilotService()

ACTIVE_INCIDENT_STATUSES = ("open", "acknowledged", "in_progress")

HEALTH_RANK = {
    "critical": 3,
    "warning": 2,
    "healthy": 1,
    "unknown": 0,
}

ANOMALY_RANK = {
    "critical": 3,
    "warning": 2,
    "normal": 1,
    "insufficient_data": 0,
}


def _latest_telemetry(db: Session, machine_id: int):
    return (
        db.query(Telemetry)
        .filter(Telemetry.machine_id == machine_id)
        .order_by(
            Telemetry.recorded_at.desc(),
            Telemetry.id.desc(),
        )
        .first()
    )


def _analyze_anomaly(
    db: Session,
    machine_id: int,
    telemetry,
) -> dict:
    try:
        return analyze_machine_anomaly(
            db=db,
            machine_id=machine_id,
            latest_telemetry=telemetry,
        )

    except ValueError as exc:
        return {
            "machine_id": machine_id,
            "telemetry_id": telemetry.id,
            "recorded_at": telemetry.recorded_at,
            "is_anomaly": False,
            "anomaly_score": None,
            "risk_level": "insufficient_data",
            "training_records": 0,
            "analysis_status": "insufficient_data",
            "message": str(exc),
        }


def _active_incidents_by_machine(db: Session) -> dict:
    incidents = (
        db.query(Incident)
        .filter(
            Incident.status.in_(ACTIVE_INCIDENT_STATUSES)
        )
        .order_by(Incident.created_at.desc())
        .all()
    )

    grouped = {}

    for incident in incidents:
        grouped.setdefault(
            incident.machine_id,
            [],
        ).append(incident)

    return grouped


def build_plant_operations_summary(
    db: Session,
    selected_machine_summary: dict | None = None,
) -> dict:
    """
    Build fleet-wide operational evidence.

    This function does not modify machine, telemetry,
    or incident records.
    """

    now = datetime.utcnow()
    recent_cutoff = now - timedelta(minutes=2)

    machines = (
        db.query(Machine)
        .order_by(Machine.id.asc())
        .all()
    )

    incidents_by_machine = _active_incidents_by_machine(db)

    selected_machine_id = None
    selected_anomaly = None

    if selected_machine_summary:
        selected_machine_id = (
            selected_machine_summary["machine"]["id"]
        )

        selected_anomaly = (
            selected_machine_summary["anomaly"]
        )

    fleet = []

    for machine in machines:

        telemetry = _latest_telemetry(
            db,
            machine.id,
        )

        machine_incidents = incidents_by_machine.get(
            machine.id,
            [],
        )

        if telemetry is None:
            fleet.append({
                "id": machine.id,
                "machine_code": machine.machine_code,
                "name": machine.name,
                "location": machine.location,
                "is_active": machine.is_active,
                "connectivity_status": "no_telemetry",
                "telemetry_is_stale": None,
                "telemetry_age_seconds": None,
                "health_score": None,
                "health_status": "unknown",
                "anomaly_score": None,
                "anomaly_risk_level": "insufficient_data",
                "active_incident_count": len(
                    machine_incidents
                ),
                "active_incidents": [
                    {
                        "id": item.id,
                        "severity": item.severity,
                        "status": item.status,
                        "title": item.title,
                    }
                    for item in machine_incidents
                ],
                "telemetry": None,
            })

            continue

        age_seconds = max(
            0,
            int(
                (
                    now - telemetry.recorded_at
                ).total_seconds()
            ),
        )

        is_online = (
            telemetry.recorded_at >= recent_cutoff
        )

        health = evaluate_machine_health(
            temperature=float(telemetry.temperature),
            vibration=float(telemetry.vibration),
            power_consumption=float(
                telemetry.power_consumption
            ),
            rpm=float(telemetry.rpm),
        )

        if machine.id == selected_machine_id:
            anomaly = selected_anomaly
        else:
            anomaly = _analyze_anomaly(
                db,
                machine.id,
                telemetry,
            )

        fleet.append({
            "id": machine.id,
            "machine_code": machine.machine_code,
            "name": machine.name,
            "location": machine.location,
            "is_active": machine.is_active,
            "connectivity_status": (
                "online" if is_online else "offline"
            ),
            "telemetry_is_stale": not is_online,
            "telemetry_age_seconds": age_seconds,
            "telemetry_recorded_at": telemetry.recorded_at,
            "health_score": health.health_score,
            "health_status": health.status,
            "anomaly_score": anomaly.get(
                "anomaly_score"
            ),
            "anomaly_risk_level": anomaly.get(
                "risk_level",
                "insufficient_data",
            ),
            "anomaly_is_anomaly": anomaly.get(
                "is_anomaly"
            ),
            "active_incident_count": len(
                machine_incidents
            ),
            "active_incidents": [
                {
                    "id": item.id,
                    "severity": item.severity,
                    "status": item.status,
                    "title": item.title,
                }
                for item in machine_incidents
            ],
            "telemetry": {
                "temperature_c": float(
                    telemetry.temperature
                ),
                "vibration_mm_s": float(
                    telemetry.vibration
                ),
                "power_kw": float(
                    telemetry.power_consumption
                ),
                "rpm": float(telemetry.rpm),
            },
        })

    # Deterministic evidence ordering.
    # This is NOT a failure probability.

    ranked = sorted(
        fleet,
        key=lambda item: (
            HEALTH_RANK.get(
                item["health_status"],
                0,
            ),
            ANOMALY_RANK.get(
                item["anomaly_risk_level"],
                0,
            ),
            item["active_incident_count"],
            (
                1
                if item["connectivity_status"] == "offline"
                else 0
            ),
        ),
        reverse=True,
    )

    ranking = []
    previous_key = None
    current_rank = 0

    for item in ranked:

        key = (
            HEALTH_RANK.get(
                item["health_status"],
                0,
            ),
            ANOMALY_RANK.get(
                item["anomaly_risk_level"],
                0,
            ),
            item["active_incident_count"],
            (
                1
                if item["connectivity_status"] == "offline"
                else 0
            ),
        )

        if key != previous_key:
            current_rank += 1
            previous_key = key

        ranking.append({
            "rank": current_rank,
            "machine_id": item["id"],
            "machine_code": item["machine_code"],
            "name": item["name"],
            "health_status": item["health_status"],
            "health_score": item["health_score"],
            "anomaly_risk_level": item[
                "anomaly_risk_level"
            ],
            "anomaly_score": item["anomaly_score"],
            "connectivity_status": item[
                "connectivity_status"
            ],
            "active_incident_count": item[
                "active_incident_count"
            ],
            "ranking_basis": (
                "Health severity, anomaly risk, active "
                "incident count, then offline connectivity. "
                "This is an evidence ordering, not a "
                "probability of failure."
            ),
        })

    return {
        "snapshot_at": now,
        "machine_count": len(fleet),
        "active_incident_count": sum(
            item["active_incident_count"]
            for item in fleet
        ),
        "ranking_method": (
            "Lexicographic evidence ordering: health severity "
            "(critical > warning > healthy > unknown), "
            "anomaly risk "
            "(critical > warning > normal > insufficient_data), "
            "active incident count, then offline connectivity. "
            "No failure probability is calculated."
        ),
        "machines": fleet,
        "risk_ranking": ranking,
    }


def build_operations_summary(
    db: Session,
    machine_id: int,
) -> dict:

    machine = (
        db.query(Machine)
        .filter(Machine.id == machine_id)
        .first()
    )

    if machine is None:
        raise HTTPException(
            status_code=404,
            detail="Machine not found.",
        )

    latest_telemetry = _latest_telemetry(
        db,
        machine_id,
    )

    if latest_telemetry is None:
        raise HTTPException(
            status_code=404,
            detail="No telemetry available for this machine.",
        )

    now = datetime.utcnow()

    recent_cutoff = now - timedelta(minutes=2)

    telemetry_last_received_at = (
        latest_telemetry.recorded_at
    )

    is_online = (
        telemetry_last_received_at >= recent_cutoff
    )

    telemetry_is_stale = not is_online

    connectivity_status = (
        "online" if is_online else "offline"
    )

    telemetry_age_seconds = max(
        0,
        int(
            (
                now - telemetry_last_received_at
            ).total_seconds()
        ),
    )

    temperature = float(
        latest_telemetry.temperature
    )

    vibration = float(
        latest_telemetry.vibration
    )

    power_consumption = float(
        latest_telemetry.power_consumption
    )

    rpm = float(latest_telemetry.rpm)

    health = evaluate_machine_health(
        temperature=temperature,
        vibration=vibration,
        power_consumption=power_consumption,
        rpm=rpm,
    )

    health_status = health.status

    displayed_status = (
        health_status if is_online else "offline"
    )

    anomaly = _analyze_anomaly(
        db,
        machine_id,
        latest_telemetry,
    )

    maintenance = assess_machine_maintenance(
        db=db,
        machine_id=machine_id,
        latest_telemetry=latest_telemetry,
        anomaly_result=anomaly,
    )

    incidents = (
        db.query(Incident)
        .filter(
            Incident.machine_id == machine_id,
            Incident.status.in_(
                ACTIVE_INCIDENT_STATUSES
            ),
        )
        .order_by(Incident.created_at.desc())
        .all()
    )

    try:
        energy = get_energy_analytics(
            machine_id=machine_id,
            hours=1,
            db=db,
        )

    except HTTPException as exc:

        if exc.status_code == 404:
            energy = {
                "status": "unavailable",
                "message": exc.detail,
                "period": {
                    "hours": 1,
                },
            }
        else:
            raise

    machine_data = {
        "id": machine.id,
        "machine_code": machine.machine_code,
        "name": machine.name,
        "machine_type": machine.machine_type,
        "location": machine.location,
        "status": displayed_status,
        "connectivity_status": connectivity_status,
        "health_status": health_status,
        "is_active": machine.is_active,
        "is_online": is_online,
        "telemetry_is_stale": telemetry_is_stale,
        "telemetry_last_received_at": (
            telemetry_last_received_at
        ),
        "telemetry_age_seconds": telemetry_age_seconds,
        "temperature": temperature,
        "vibration": vibration,
        "power_consumption": power_consumption,
        "rpm": rpm,
        "health_score": health.health_score,
    }

    telemetry_data = {
        "id": latest_telemetry.id,
        "machine_id": latest_telemetry.machine_id,
        "temperature": temperature,
        "vibration": vibration,
        "power_consumption": power_consumption,
        "rpm": rpm,
        "recorded_at": latest_telemetry.recorded_at,
        "is_stale": telemetry_is_stale,
        "age_seconds": telemetry_age_seconds,
    }

    health_data = {
        "health_score": health.health_score,
        "status": health.status,
        "temperature_status": health.temperature_status,
        "vibration_status": health.vibration_status,
        "power_status": health.power_status,
        "rpm_status": health.rpm_status,
    }

    incident_data = [
        {
            "id": incident.id,
            "severity": incident.severity,
            "title": incident.title,
            "description": incident.description,
            "temperature": incident.temperature,
            "vibration": incident.vibration,
            "power_consumption": incident.power_consumption,
            "rpm": incident.rpm,
            "health_score": incident.health_score,
            "status": incident.status,
            "created_at": incident.created_at,
            "resolved_at": incident.resolved_at,
        }
        for incident in incidents
    ]

    summary = {
        "snapshot": {
            "telemetry_id": latest_telemetry.id,
            "recorded_at": latest_telemetry.recorded_at,
            "telemetry_is_stale": telemetry_is_stale,
            "telemetry_age_seconds": telemetry_age_seconds,
        },
        "units": {
            "temperature": "°C",
            "vibration": "mm/s",
            "power_consumption": "kW",
            "energy": "kWh",
            "rpm": "RPM",
        },
        "machine": machine_data,
        "telemetry": telemetry_data,
        "health": health_data,
        "anomaly": anomaly,
        "maintenance": maintenance,
        "incidents": incident_data,
        "energy": energy,
    }

    # Attach fleet-wide evidence for comparison questions.
    summary["plant_operations"] = (
        build_plant_operations_summary(
            db=db,
            selected_machine_summary=summary,
        )
    )

    return summary


@router.post("/chat")
def chat_with_copilot(
    request: CopilotRequest,
    db: Session = Depends(get_db),
):

    operations_summary = build_operations_summary(
        db=db,
        machine_id=request.machine_id,
    )

    try:
        answer = copilot_service.ask(
            question=request.question,
            operations_summary=operations_summary,
        )

    except RuntimeError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    return {
        "machine_id": request.machine_id,
        "question": request.question,
        "answer": answer,
        "evidence_snapshot": operations_summary[
            "snapshot"
        ],
        "evidence": {
            "machine": operations_summary["machine"],
            "telemetry": operations_summary["telemetry"],
            "health": operations_summary["health"],
            "anomaly": operations_summary["anomaly"],
            "maintenance": operations_summary["maintenance"],
            "energy": operations_summary["energy"],
            "active_incidents": operations_summary[
                "incidents"
            ],
            "plant_operations": operations_summary[
                "plant_operations"
            ],
            "units": operations_summary["units"],
        },
    }