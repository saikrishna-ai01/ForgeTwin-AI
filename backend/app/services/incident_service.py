from datetime import datetime

from sqlalchemy.orm import Session

from app.models.incident import Incident
from app.models.machine import Machine
from app.models.telemetry import Telemetry
from app.services.machine_health import evaluate_machine_health


ACTIVE_STATUSES = {"open", "acknowledged", "in_progress"}
ACTIONABLE_STATUSES = {"warning", "critical"}
REQUIRED_HEALTHY_READINGS = 3

STATUS_PRIORITY = {
    "in_progress": 3,
    "acknowledged": 2,
    "open": 1,
}


def _incident_title(machine: Machine, severity: str) -> str:
    if severity == "critical":
        return f"Critical condition detected - {machine.name}"

    return f"Machine health degradation - {machine.name}"


def _incident_description(
    machine: Machine,
    telemetry: Telemetry,
    severity: str,
) -> str:
    return (
        f"{machine.name} is operating in {severity} condition. "
        f"Latest telemetry: "
        f"temperature {telemetry.temperature:.2f} deg C, "
        f"vibration {telemetry.vibration:.2f} mm/s, "
        f"power {telemetry.power_consumption:.2f} kW, "
        f"RPM {telemetry.rpm:.1f}."
    )


def _update_incident_telemetry(
    incident: Incident,
    machine: Machine,
    telemetry: Telemetry,
    severity: str,
) -> None:
    incident.severity = severity
    incident.title = _incident_title(machine, severity)
    incident.description = _incident_description(
        machine,
        telemetry,
        severity,
    )

    incident.temperature = telemetry.temperature
    incident.vibration = telemetry.vibration
    incident.power_consumption = telemetry.power_consumption
    incident.rpm = telemetry.rpm
    incident.health_score = machine.health_score

    # A new unhealthy reading invalidates previous recovery confirmation.
    incident.recovery_confirmed_at = None


def _has_consecutive_healthy_readings(
    db: Session,
    machine_id: int,
) -> bool:
    """Return True only when the latest three persisted readings are healthy."""

    readings = (
        db.query(Telemetry)
        .filter(Telemetry.machine_id == machine_id)
        .order_by(
            Telemetry.recorded_at.desc(),
            Telemetry.id.desc(),
        )
        .limit(REQUIRED_HEALTHY_READINGS)
        .all()
    )

    if len(readings) < REQUIRED_HEALTHY_READINGS:
        return False

    for reading in readings:
        result = evaluate_machine_health(
            temperature=reading.temperature,
            vibration=reading.vibration,
            power_consumption=reading.power_consumption,
            rpm=reading.rpm,
        )

        if result.status != "healthy":
            return False

    return True


def _get_machine_incidents(
    db: Session,
    machine_id: int,
) -> list[Incident]:
    return (
        db.query(Incident)
        .filter(Incident.machine_id == machine_id)
        .order_by(
            Incident.created_at.desc(),
            Incident.id.desc(),
        )
        .all()
    )


def _select_primary_active_incident(
    incidents: list[Incident],
) -> Incident:
    """Select the active incident with the highest operator-status priority."""

    return max(
        incidents,
        key=lambda item: (
            STATUS_PRIORITY.get(item.status, 0),
            item.created_at,
            item.id,
        ),
    )


def _confirm_recovery(
    db: Session,
    incidents: list[Incident],
) -> None:
    """Record recovery confirmation without changing operator-managed status."""

    now = datetime.utcnow()
    changed = False

    for incident in incidents:
        if (
            incident.status in ACTIVE_STATUSES | {"resolved"}
            and incident.recovery_confirmed_at is None
        ):
            incident.recovery_confirmed_at = now
            changed = True

    if changed:
        db.commit()


def create_or_update_incident(
    db: Session,
    machine: Machine,
    telemetry: Telemetry,
) -> Incident | None:
    """
    Maintain incident records for a machine.

    Rules:
    1. Offline machines do not generate incidents.
    2. Warning and critical conditions create or update incidents.
    3. All active incidents receive the latest telemetry.
    4. Three consecutive healthy readings confirm recovery.
    5. Recovery confirmation never automatically resolves incidents.
    6. A new incident is not created until previous recovery is confirmed.
    """

    try:
        # Validate that the supplied telemetry belongs to this machine.
        if telemetry.machine_id != machine.id:
            raise ValueError(
                "Telemetry machine_id does not match the supplied machine."
            )

        if machine.status == "offline":
            return None

        incidents = _get_machine_incidents(db, machine.id)

        active_incidents = [
            incident
            for incident in incidents
            if incident.status in ACTIVE_STATUSES
        ]

        # ---------------------------------------------------------
        # HEALTHY MACHINE: confirm recovery after three readings.
        # ---------------------------------------------------------
        if machine.status == "healthy":
            if _has_consecutive_healthy_readings(db, machine.id):
                _confirm_recovery(db, incidents)

            # Do not automatically resolve incidents.
            return None

        # Ignore statuses that should not generate incidents.
        if machine.status not in ACTIONABLE_STATUSES:
            return None

        severity = machine.status

        # ---------------------------------------------------------
        # UPDATE EXISTING ACTIVE INCIDENTS.
        # ---------------------------------------------------------
        if active_incidents:
            for incident in active_incidents:
                _update_incident_telemetry(
                    incident=incident,
                    machine=machine,
                    telemetry=telemetry,
                    severity=severity,
                )

            primary_incident = _select_primary_active_incident(
                active_incidents
            )

            db.commit()
            db.refresh(primary_incident)

            return primary_incident

        # ---------------------------------------------------------
        # CHECK PREVIOUS RESOLVED INCIDENT RECOVERY.
        # ---------------------------------------------------------
        latest_incident = incidents[0] if incidents else None

        if (
            latest_incident is not None
            and latest_incident.status == "resolved"
            and latest_incident.recovery_confirmed_at is None
        ):
            # Do not create another incident until recovery is confirmed.
            return None

        # ---------------------------------------------------------
        # CREATE NEW INCIDENT.
        # ---------------------------------------------------------
        incident = Incident(
            machine_id=machine.id,
            severity=severity,
            title=_incident_title(machine, severity),
            description=_incident_description(
                machine,
                telemetry,
                severity,
            ),
            temperature=telemetry.temperature,
            vibration=telemetry.vibration,
            power_consumption=telemetry.power_consumption,
            rpm=telemetry.rpm,
            health_score=machine.health_score,
            status="open",
        )

        db.add(incident)
        db.commit()
        db.refresh(incident)

        return incident

    except Exception:
        db.rollback()
        raise
