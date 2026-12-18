from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.machine import Machine
from app.models.telemetry import Telemetry


router = APIRouter(
    prefix="/analytics/energy",
    tags=["Energy Analytics"],
)


@router.get("/{machine_id}")
def get_energy_analytics(
    machine_id: int,
    hours: int = Query(
        default=1,
        ge=1,
        le=24,
        description="Number of hours of telemetry to analyze.",
    ),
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
            detail="Machine not found.",
        )

    now = datetime.utcnow()

    requested_duration_seconds = hours * 3600

    cutoff = now - timedelta(hours=hours)

    telemetry_records = (
        db.query(Telemetry)
        .filter(
            Telemetry.machine_id == machine_id,
            Telemetry.recorded_at >= cutoff,
            Telemetry.recorded_at <= now,
        )
        .order_by(
            Telemetry.recorded_at.asc(),
            Telemetry.id.asc(),
        )
        .all()
    )

    if not telemetry_records:
        raise HTTPException(
            status_code=404,
            detail="No telemetry available for the requested period.",
        )

    power_values = [
        float(record.power_consumption)
        for record in telemetry_records
    ]

    average_power = (
        sum(power_values) / len(power_values)
    )

    peak_power = max(power_values)
    minimum_power = min(power_values)

    estimated_energy_kwh = 0.0

    valid_interval_count = 0
    excluded_interval_count = 0
    coverage_duration_seconds = 0.0

    # Trapezoidal integration of power over valid intervals.
    #
    # Intervals longer than 60 seconds are excluded to avoid
    # estimating energy across disconnected telemetry periods.

    for current, next_record in zip(
        telemetry_records,
        telemetry_records[1:],
    ):
        elapsed_seconds = (
            next_record.recorded_at
            - current.recorded_at
        ).total_seconds()

        if elapsed_seconds <= 0:
            excluded_interval_count += 1
            continue

        if elapsed_seconds > 60:
            excluded_interval_count += 1
            continue

        average_interval_power = (
            float(current.power_consumption)
            + float(next_record.power_consumption)
        ) / 2.0

        interval_energy_kwh = (
            average_interval_power
            * elapsed_seconds
            / 3600.0
        )

        estimated_energy_kwh += interval_energy_kwh

        coverage_duration_seconds += elapsed_seconds

        valid_interval_count += 1

    coverage_duration_seconds = min(
        coverage_duration_seconds,
        requested_duration_seconds,
    )

    coverage_duration_minutes = (
        coverage_duration_seconds / 60.0
    )

    coverage_percentage = (
        coverage_duration_seconds
        / requested_duration_seconds
    ) * 100.0

    coverage_percentage = min(
        100.0,
        coverage_percentage,
    )

    if coverage_percentage >= 95:
        coverage_status = "complete"
    elif coverage_percentage >= 50:
        coverage_status = "partial"
    else:
        coverage_status = "insufficient"

    first_record = telemetry_records[0]
    latest = telemetry_records[-1]

    high_consumption_threshold = 20.0

    high_consumption_readings = [
        record
        for record in telemetry_records
        if float(record.power_consumption)
        >= high_consumption_threshold
    ]

    high_consumption_percentage = (
        len(high_consumption_readings)
        / len(telemetry_records)
    ) * 100.0

    if peak_power >= 20:
        energy_status = "high"
    elif average_power >= 17:
        energy_status = "elevated"
    else:
        energy_status = "normal"

    return {
        "machine": {
            "id": machine.id,
            "machine_code": machine.machine_code,
            "name": machine.name,
            "location": machine.location,
        },

        "period": {
            "hours": hours,
            "requested_duration_seconds": (
                requested_duration_seconds
            ),
            "from": first_record.recorded_at,
            "to": latest.recorded_at,
            "telemetry_records": len(
                telemetry_records
            ),
        },

        "coverage": {
            "duration_seconds": round(
                coverage_duration_seconds,
                2,
            ),
            "duration_minutes": round(
                coverage_duration_minutes,
                2,
            ),
            "percentage": round(
                coverage_percentage,
                2,
            ),
            "status": coverage_status,
            "valid_intervals": valid_interval_count,
            "excluded_intervals": excluded_interval_count,
            "maximum_interval_gap_seconds": 60,
        },

        "energy": {
            "current_power_kw": round(
                float(latest.power_consumption),
                2,
            ),
            "average_power_kw": round(
                average_power,
                2,
            ),
            "peak_power_kw": round(
                peak_power,
                2,
            ),
            "minimum_power_kw": round(
                minimum_power,
                2,
            ),
            "estimated_energy_kwh": round(
                estimated_energy_kwh,
                3,
            ),
            "energy_status": energy_status,
        },

        "high_consumption": {
            "threshold_kw": high_consumption_threshold,
            "readings": len(
                high_consumption_readings
            ),
            "percentage": round(
                high_consumption_percentage,
                2,
            ),
        },

        "latest_reading": {
            "power_consumption": round(
                float(latest.power_consumption),
                2,
            ),
            "recorded_at": latest.recorded_at,
        },
    }