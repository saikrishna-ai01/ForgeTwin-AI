from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.machine import Machine
from app.models.telemetry import Telemetry
from app.models.incident import Incident
from app.services.machine_health import evaluate_machine_health


router = APIRouter(
    prefix="/operations",
    tags=["Operations"],
)


@router.get("/live")
def get_live_operations(db: Session = Depends(get_db)):
    machines = (
        db.query(Machine)
        .filter(Machine.is_active.is_(True))
        .order_by(Machine.id.asc())
        .all()
    )

    now = datetime.utcnow()
    recent_cutoff = now - timedelta(minutes=2)

    machine_data = []

    healthy_count = 0
    warning_count = 0
    critical_count = 0
    offline_count = 0
    total_power = 0.0

    for machine in machines:
        latest = (
            db.query(Telemetry)
            .filter(Telemetry.machine_id == machine.id)
            .order_by(Telemetry.recorded_at.desc())
            .first()
        )

        # -----------------------------------------------------
        # RETRIEVE LATEST KNOWN TELEMETRY
        # -----------------------------------------------------

        if latest is not None:
            temperature = float(latest.temperature)
            vibration = float(latest.vibration)
            power_consumption = float(latest.power_consumption)
            rpm = float(latest.rpm)

            last_updated = latest.recorded_at
            telemetry_last_received_at = latest.recorded_at

            telemetry_age_seconds = max(
                0,
                int(
                    (
                        now - latest.recorded_at
                    ).total_seconds()
                ),
            )

            is_online = latest.recorded_at >= recent_cutoff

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

            last_updated = machine.updated_at
            telemetry_last_received_at = None
            telemetry_age_seconds = None

            is_online = False

        telemetry_is_stale = not is_online

        connectivity_status = (
            "online" if is_online else "offline"
        )

        # -----------------------------------------------------
        # EVALUATE LATEST-KNOWN SENSOR HEALTH
        # -----------------------------------------------------

        health = evaluate_machine_health(
            temperature=temperature,
            vibration=vibration,
            power_consumption=power_consumption,
            rpm=rpm,
        )

        health_score = round(
            float(health.health_score),
            1,
        )

        health_status = health.status

        # -----------------------------------------------------
        # DETERMINE CONNECTIVITY-AWARE STATUS
        # -----------------------------------------------------

        if not is_online:
            live_status = "offline"
            offline_count += 1

        else:
            live_status = health_status

            if health_status == "healthy":
                healthy_count += 1

            elif health_status == "warning":
                warning_count += 1

            elif health_status == "critical":
                critical_count += 1

        # -----------------------------------------------------
        # LIVE POWER CALCULATION
        # -----------------------------------------------------
        # Offline machines do not contribute assumed live power.
        # Their last-known power reading is still returned
        # separately in machine telemetry data.
        # -----------------------------------------------------

        if is_online:
            total_power += power_consumption

        # -----------------------------------------------------
        # MACHINE RESPONSE
        # -----------------------------------------------------

        machine_data.append(
            {
                "id": machine.id,
                "machine_code": machine.machine_code,
                "name": machine.name,
                "machine_type": machine.machine_type,
                "location": machine.location,

                # Connectivity-aware status.
                "status": live_status,
                "connectivity_status": connectivity_status,
                "health_status": health_status,

                # Registration state is separate from connectivity.
                "is_active": machine.is_active,
                "is_online": is_online,

                # Health assessment.
                "health_score": health_score,

                # Latest-known sensor readings.
                "temperature": round(temperature, 2),
                "vibration": round(vibration, 2),
                "power_consumption": round(
                    power_consumption,
                    2,
                ),
                "rpm": round(rpm, 1),

                # Telemetry freshness.
                "telemetry_is_stale": telemetry_is_stale,
                "telemetry_last_received_at": (
                    telemetry_last_received_at
                ),
                "telemetry_age_seconds": telemetry_age_seconds,

                # Preserve the existing response field.
                "last_updated": last_updated,
            }
        )

    # ---------------------------------------------------------
    # ACTIVE INCIDENT COUNT
    # ---------------------------------------------------------

    active_incidents = (
        db.query(Incident)
        .filter(Incident.status == "open")
        .count()
    )

    # ---------------------------------------------------------
    # LIVE PLANT SUMMARY
    # ---------------------------------------------------------

    return {
        "timestamp": now,

        "plant": {
            "machines_total": len(machines),
            "machines_online": len(machines) - offline_count,
            "machines_offline": offline_count,
            "healthy": healthy_count,
            "warning": warning_count,
            "critical": critical_count,
            "active_incidents": active_incidents,
            "total_power_kw": round(total_power, 2),
        },

        "machines": machine_data,
    }