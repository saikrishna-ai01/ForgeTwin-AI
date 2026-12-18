from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.machine import Machine
from app.models.telemetry import Telemetry
from app.models.incident import Incident

from app.schemas.dashboard import DashboardResponse
from app.schemas.machine import MachineResponse

from app.services.maintenance_service import assess_machine_maintenance
from app.services.machine_health import evaluate_machine_health
from app.services.anomaly_service import analyze_machine_anomaly


router = APIRouter(prefix="/machines", tags=["Machines"])

# =========================================================
# CREATE MACHINE
# =========================================================

@router.post("/", response_model=MachineResponse)
def create_machine(
    machine_code: str,
    name: str,
    machine_type: str,
    location: str,
    db: Session = Depends(get_db),
):
    machine = Machine(
        machine_code=machine_code,
        name=name,
        machine_type=machine_type,
        location=location,
    )

    db.add(machine)
    db.commit()
    db.refresh(machine)

    return machine


# =========================================================
# GET ALL MACHINES
# =========================================================

@router.get("/", response_model=list[MachineResponse])
def get_machines(db: Session = Depends(get_db)):
    return (
        db.query(Machine)
        .order_by(Machine.id.asc())
        .all()
    )


# =========================================================
# DASHBOARD SUMMARY
# =========================================================

@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(db: Session = Depends(get_db)):
    """
    Calculate dashboard machine health and connectivity.

    Online:
        Latest telemetry is no older than two minutes.

    Offline:
        Telemetry is missing or older than two minutes.

    Health categories are calculated from the latest
    known telemetry, even when a machine is offline.

    This endpoint does not modify database machine records.
    """

    machines = (
        db.query(Machine)
        .filter(Machine.is_active.is_(True))
        .order_by(Machine.id.asc())
        .all()
    )

    now = datetime.utcnow()
    recent_cutoff = now - timedelta(minutes=2)

    online_machines = 0
    offline_machines = 0

    healthy_machines = 0
    warning_machines = 0
    critical_machines = 0

    dashboard_machines = []

    for machine in machines:

        latest = (
            db.query(Telemetry)
            .filter(
                Telemetry.machine_id == machine.id
            )
            .order_by(
                Telemetry.recorded_at.desc(),
                Telemetry.id.desc(),
            )
            .first()
        )

        if latest is not None:

            temperature = float(latest.temperature)
            vibration = float(latest.vibration)
            power_consumption = float(
                latest.power_consumption
            )
            rpm = float(latest.rpm)

            is_online = (
                latest.recorded_at >= recent_cutoff
            )

            last_updated = latest.recorded_at

        else:

            temperature = (
                float(machine.temperature)
                if machine.temperature is not None
                else 0.0
            )

            vibration = (
                float(machine.vibration)
                if machine.vibration is not None
                else 0.0
            )

            power_consumption = (
                float(machine.power_consumption)
                if machine.power_consumption is not None
                else 0.0
            )

            rpm = (
                float(machine.rpm)
                if machine.rpm is not None
                else 0.0
            )

            is_online = False
            last_updated = machine.updated_at

        health = evaluate_machine_health(
            temperature=temperature,
            vibration=vibration,
            power_consumption=power_consumption,
            rpm=rpm,
        )

        # Health counts are based on known telemetry.
        if latest is not None:

            if health.status == "healthy":
                healthy_machines += 1

            elif health.status == "warning":
                warning_machines += 1

            elif health.status == "critical":
                critical_machines += 1

        if is_online:
            online_machines += 1
            displayed_status = health.status

        else:
            offline_machines += 1
            displayed_status = "offline"

        dashboard_machines.append({
            "id": machine.id,
            "machine_code": machine.machine_code,
            "name": machine.name,
            "machine_type": machine.machine_type,
            "location": machine.location,
            "status": displayed_status,
            "temperature": temperature,
            "vibration": vibration,
            "power_consumption": power_consumption,
            "rpm": rpm,
            "health_score": health.health_score,
            "is_active": machine.is_active,
            "created_at": machine.created_at,
            "updated_at": last_updated,
        })

    return DashboardResponse(
        total_machines=len(machines),
        online_machines=online_machines,
        healthy_machines=healthy_machines,
        warning_machines=warning_machines,
        critical_machines=critical_machines,
        offline_machines=offline_machines,
        machines=dashboard_machines,
    )


# =========================================================
# MACHINE OPERATIONS SUMMARY
# =========================================================

@router.get("/{machine_id}/operations-summary")
def get_machine_operations_summary(
    machine_id: int,
    db: Session = Depends(get_db),
):

    machine = (
        db.query(Machine)
        .filter(Machine.id == machine_id)
        .first()
    )

    if machine is None:
        raise HTTPException(
            status_code=404,
            detail="Machine not found",
        )

    latest_telemetry = (
        db.query(Telemetry)
        .filter(
            Telemetry.machine_id == machine_id
        )
        .order_by(
            Telemetry.recorded_at.desc(),
            Telemetry.id.desc(),
        )
        .first()
    )

    if latest_telemetry is None:
        raise HTTPException(
            status_code=404,
            detail="No telemetry available for this machine",
        )

    # -----------------------------------------------------
    # TELEMETRY FRESHNESS
    # -----------------------------------------------------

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

    # -----------------------------------------------------
    # SENSOR READINGS
    # -----------------------------------------------------

    temperature = float(latest_telemetry.temperature)
    vibration = float(latest_telemetry.vibration)

    power_consumption = float(
        latest_telemetry.power_consumption
    )

    rpm = float(latest_telemetry.rpm)

    # -----------------------------------------------------
    # MACHINE HEALTH
    # -----------------------------------------------------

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

    # -----------------------------------------------------
    # ANOMALY ANALYSIS
    # -----------------------------------------------------

    try:

        anomaly = analyze_machine_anomaly(
            db=db,
            machine_id=machine_id,
            latest_telemetry=latest_telemetry,
        )

    except ValueError as exc:

        # Insufficient ML training history should not
        # prevent the engineering health assessment.

        anomaly = {
            "is_anomaly": False,
            "anomaly_score": None,
            "risk_level": "insufficient_data",
            "training_records": 0,
            "available_training_records": 0,
            "analysis_status": "insufficient_data",
            "message": str(exc),
        }

    # -----------------------------------------------------
    # MAINTENANCE ASSESSMENT
    # -----------------------------------------------------

    try:

        maintenance = assess_machine_maintenance(
            db=db,
            machine_id=machine_id,
            latest_telemetry=latest_telemetry,
            anomaly_result=anomaly,
        )

    except ValueError as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    # -----------------------------------------------------
    # ACTIVE INCIDENTS
    # -----------------------------------------------------

    active_incidents = (
        db.query(Incident)
        .filter(
            Incident.machine_id == machine_id,
            Incident.status == "open",
        )
        .order_by(Incident.created_at.desc())
        .all()
    )

    # -----------------------------------------------------
    # OPERATIONS SUMMARY RESPONSE
    # -----------------------------------------------------

    return {

        "snapshot": {
            "telemetry_id": latest_telemetry.id,
            "recorded_at": latest_telemetry.recorded_at,
            "telemetry_is_stale": telemetry_is_stale,
            "telemetry_age_seconds": telemetry_age_seconds,
        },

        "machine": {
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

            "health_score": health.health_score,

            "telemetry_is_stale": telemetry_is_stale,
            "telemetry_last_received_at": (
                telemetry_last_received_at
            ),
            "telemetry_age_seconds": telemetry_age_seconds,
        },

        "telemetry": {
            "id": latest_telemetry.id,
            "temperature": temperature,
            "vibration": vibration,
            "power_consumption": power_consumption,
            "rpm": rpm,
            "recorded_at": latest_telemetry.recorded_at,
            "is_stale": telemetry_is_stale,
            "age_seconds": telemetry_age_seconds,
        },

        "health": {
            "health_score": health.health_score,
            "status": health.status,
            "temperature_status": health.temperature_status,
            "vibration_status": health.vibration_status,
            "power_status": health.power_status,
            "rpm_status": health.rpm_status,
        },

        "anomaly": {
            "is_anomaly": anomaly.get(
                "is_anomaly", False
            ),

            "anomaly_score": anomaly.get(
                "anomaly_score"
            ),

            "risk_level": anomaly.get(
                "risk_level", "insufficient_data"
            ),

            "training_records": anomaly.get(
                "training_records", 0
            ),

            "available_training_records": anomaly.get(
                "available_training_records"
            ),

            "analysis_status": anomaly.get(
                "analysis_status", "completed"
            ),

            "message": anomaly.get("message"),

            "model_trained_at": anomaly.get(
                "model_trained_at"
            ),

            "model_age_seconds": anomaly.get(
                "model_age_seconds"
            ),

            "model_cache_ttl_seconds": anomaly.get(
                "model_cache_ttl_seconds"
            ),

            "model_training_latest_telemetry_id": anomaly.get(
                "model_training_latest_telemetry_id"
            ),

            "model_is_cached": anomaly.get(
                "model_is_cached"
            ),
        },

        "maintenance": {
            "maintenance_priority": (
                maintenance.maintenance_priority
            ),

            "recommended_action": (
                maintenance.recommended_action
            ),

            "temperature_trend": (
                maintenance.temperature_trend
            ),

            "vibration_trend": (
                maintenance.vibration_trend
            ),

            "power_trend": (
                maintenance.power_trend
            ),

            "rpm_trend": (
                maintenance.rpm_trend
            ),

            "evidence": maintenance.evidence,
            "assessed_at": maintenance.assessed_at,
        },

        "incidents": [
            {
                "id": incident.id,
                "severity": incident.severity,
                "title": incident.title,
                "description": incident.description,

                "temperature": incident.temperature,
                "vibration": incident.vibration,
                "power_consumption": (
                    incident.power_consumption
                ),
                "rpm": incident.rpm,

                "health_score": incident.health_score,
                "status": incident.status,

                "created_at": incident.created_at,
                "resolved_at": incident.resolved_at,
            }
            for incident in active_incidents
        ],
    }


# =========================================================
# MACHINE MAINTENANCE ENDPOINT
# =========================================================

@router.get("/{machine_id}/maintenance")
def get_machine_maintenance(
    machine_id: int,
    db: Session = Depends(get_db),
):

    machine = (
        db.query(Machine)
        .filter(Machine.id == machine_id)
        .first()
    )

    if machine is None:
        raise HTTPException(
            status_code=404,
            detail="Machine not found",
        )

    try:

        latest_telemetry = (
            db.query(Telemetry)
            .filter(Telemetry.machine_id == machine_id)
            .order_by(Telemetry.recorded_at.desc(), Telemetry.id.desc())
            .first()
        )
        if latest_telemetry is None:
            raise HTTPException(
                status_code=404,
                detail="No telemetry available for this machine",
            )
        assessment = assess_machine_maintenance(
            db=db,
            machine_id=machine_id,
            latest_telemetry=latest_telemetry,
        )

    except ValueError as exc:

        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    return {
        "machine_id": assessment.machine_id,
        "machine_code": assessment.machine_code,
        "machine_name": assessment.machine_name,
        "telemetry_id": assessment.telemetry_id,
        "telemetry_recorded_at": assessment.telemetry_recorded_at,

        "status": assessment.status,
        "health_score": assessment.health_score,

        "anomaly_score": assessment.anomaly_score,
        "risk_level": assessment.risk_level,

        "temperature": assessment.temperature,
        "vibration": assessment.vibration,
        "power_consumption": assessment.power_consumption,
        "rpm": assessment.rpm,

        "temperature_trend": assessment.temperature_trend,
        "vibration_trend": assessment.vibration_trend,
        "power_trend": assessment.power_trend,
        "rpm_trend": assessment.rpm_trend,

        "maintenance_priority": (
            assessment.maintenance_priority
        ),

        "recommended_action": (
            assessment.recommended_action
        ),

        "evidence": assessment.evidence,
        "assessed_at": assessment.assessed_at,
    }
