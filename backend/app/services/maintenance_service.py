from dataclasses import dataclass
from datetime import datetime
import math

from sqlalchemy.orm import Session

from app.models.machine import Machine
from app.models.telemetry import Telemetry
from app.services.anomaly_service import analyze_machine_anomaly
from app.services.machine_health import evaluate_machine_health


# =========================================================
# MAINTENANCE ASSESSMENT
# =========================================================

@dataclass
class MaintenanceAssessment:
    machine_id: int
    machine_code: str
    machine_name: str
    status: str

    health_score: float
    anomaly_score: float
    risk_level: str

    temperature: float
    vibration: float
    power_consumption: float
    rpm: float

    temperature_trend: str
    vibration_trend: str
    power_trend: str
    rpm_trend: str

    maintenance_priority: str
    recommended_action: str
    evidence: list[str]

    telemetry_id: int
    telemetry_recorded_at: datetime

    assessed_at: datetime


# =========================================================
# CONFIGURATION
# =========================================================

DEFAULT_HISTORY_LIMIT = 100
MAX_HISTORY_LIMIT = 500

VALID_RISK_LEVELS = {
    "normal",
    "warning",
    "critical",
    "insufficient_data",
}


# =========================================================
# TELEMETRY VALIDATION
# =========================================================

def _validate_sensor_values(record: Telemetry) -> dict:
    """
    Extract and validate telemetry sensor readings.

    Reject missing, non-numeric, or non-finite readings.
    """

    values = {
        "temperature": float(record.temperature),
        "vibration": float(record.vibration),
        "power_consumption": float(
            record.power_consumption
        ),
        "rpm": float(record.rpm),
    }

    for name, value in values.items():

        if not math.isfinite(value):
            raise ValueError(
                f"Invalid telemetry value for {name}."
            )

    return values


# =========================================================
# TELEMETRY TREND CALCULATION
# =========================================================

def _calculate_trend(values: list[float]) -> str:
    """
    Calculate trend by comparing the averages of the
    first and second halves of chronological telemetry.

    Classification:
        >= 5% increase  : increasing
        <= -5% decrease : decreasing
        Otherwise       : stable

    Fewer than four observations:
        insufficient_data
    """

    if len(values) < 4:
        return "insufficient_data"

    if not all(math.isfinite(value) for value in values):
        return "insufficient_data"

    midpoint = len(values) // 2

    first_half = values[:midpoint]
    second_half = values[midpoint:]

    first_average = sum(first_half) / len(first_half)
    second_average = sum(second_half) / len(second_half)

    if first_average == 0:
        return (
            "stable"
            if second_average == 0
            else "increasing"
        )

    percentage_change = (
        (second_average - first_average)
        / abs(first_average)
    ) * 100

    if percentage_change >= 5:
        return "increasing"

    if percentage_change <= -5:
        return "decreasing"

    return "stable"


# =========================================================
# MAINTENANCE PRIORITY
# =========================================================

def _determine_priority(
    health_score: float,
    anomaly_score: float,
    risk_level: str,
    evidence_count: int = 0,
) -> str:
    """
    Determine maintenance priority from engineering
    health score and anomaly risk classification.

    The anomaly score is diagnostic, not failure probability.
    It does not independently trigger critical priority.

    evidence_count is retained for compatibility and
    diagnostics; it does not independently change priority.
    """

    normalized_risk = (
        str(risk_level).strip().lower()
    )

    if not math.isfinite(float(health_score)):
        raise ValueError("Invalid machine health score.")

    # Critical engineering condition.
    if (
        health_score < 50
        or normalized_risk == "critical"
    ):
        return "critical"

    # Significant degradation or warning condition.
    if (
        health_score < 80
        or normalized_risk == "warning"
    ):
        return "high"

    # Moderate health degradation.
    if health_score < 90:
        return "medium"

    return "low"


# =========================================================
# MAINTENANCE RECOMMENDATIONS
# =========================================================

def _build_recommendation(priority: str) -> str:
    """
    Generate an action based on maintenance priority.

    These are operational recommendations, not
    automated shutdown commands.
    """

    if priority == "critical":
        return (
            "Inspect the machine immediately and consider "
            "taking it out of service until the abnormal "
            "condition is investigated."
        )

    if priority == "high":
        return (
            "Schedule a maintenance inspection within "
            "24-48 hours and investigate the abnormal "
            "telemetry indicators."
        )

    if priority == "medium":
        return (
            "Continue monitoring the machine and schedule "
            "a preventive inspection during the next "
            "maintenance window."
        )

    return (
        "Machine is operating within the current expected "
        "range. Continue routine monitoring."
    )


# =========================================================
# TELEMETRY HISTORY
# =========================================================

def _get_telemetry_history(
    db: Session,
    machine_id: int,
    history_limit: int,
    latest_telemetry: Telemetry | None,
) -> tuple[list[Telemetry], Telemetry]:
    """
    Retrieve chronological telemetry history.

    Ensures the evaluated latest reading is included
    even when it was supplied separately.
    """

    records = (
        db.query(Telemetry)
        .filter(
            Telemetry.machine_id == machine_id
        )
        .order_by(
            Telemetry.recorded_at.desc(),
            Telemetry.id.desc(),
        )
        .limit(history_limit)
        .all()
    )

    if latest_telemetry is not None:

        if latest_telemetry.machine_id != machine_id:
            raise ValueError(
                "The supplied telemetry belongs to "
                "a different machine."
            )

        # Include the explicitly evaluated reading.
        if not any(
            record.id == latest_telemetry.id
            for record in records
        ):
            records.append(latest_telemetry)

    if not records:
        raise ValueError(
            "No telemetry available for this machine."
        )

    # Sort newest-first, then retain the requested
    # number of records.
    records.sort(
        key=lambda record: (
            record.recorded_at,
            record.id,
        ),
        reverse=True,
    )

    records = records[:history_limit]

    if latest_telemetry is None:
        latest = records[0]
    else:
        latest = latest_telemetry

    # Chronological order for trend calculation.
    ordered_records = list(reversed(records))

    return ordered_records, latest


# =========================================================
# MACHINE MAINTENANCE ASSESSMENT
# =========================================================

def assess_machine_maintenance(
    db: Session,
    machine_id: int,
    history_limit: int = DEFAULT_HISTORY_LIMIT,
    latest_telemetry: Telemetry | None = None,
    anomaly_result: dict | None = None,
) -> MaintenanceAssessment:
    """
    Assess machine condition using:

    1. Engineering health thresholds.
    2. Historical telemetry trends.
    3. ML anomaly assessment, when available.
    4. Evidence-based maintenance priority.
    5. Recommended maintenance action.

    Supplied telemetry and anomaly results are reused.

    Insufficient ML training data does not prevent
    engineering health assessment.

    This function does not calculate remaining useful life
    or probability of machine failure.
    """

    # -----------------------------------------------------
    # 1. VALIDATE INPUTS
    # -----------------------------------------------------

    if machine_id < 1:
        raise ValueError(
            "machine_id must be greater than zero."
        )

    if not isinstance(history_limit, int):
        raise ValueError(
            "history_limit must be an integer."
        )

    if not 1 <= history_limit <= MAX_HISTORY_LIMIT:
        raise ValueError(
            f"history_limit must be between 1 and "
            f"{MAX_HISTORY_LIMIT}."
        )

    # -----------------------------------------------------
    # 2. FETCH MACHINE
    # -----------------------------------------------------

    machine = (
        db.query(Machine)
        .filter(Machine.id == machine_id)
        .first()
    )

    if machine is None:
        raise ValueError("Machine not found.")

    # -----------------------------------------------------
    # 3. FETCH TELEMETRY HISTORY
    # -----------------------------------------------------

    ordered_records, latest = _get_telemetry_history(
        db=db,
        machine_id=machine_id,
        history_limit=history_limit,
        latest_telemetry=latest_telemetry,
    )

    # Validate every historical reading before calculating
    # averages and trends.
    validated_history = [
        _validate_sensor_values(record)
        for record in ordered_records
    ]

    latest_values = _validate_sensor_values(latest)

    # -----------------------------------------------------
    # 4. EXTRACT SENSOR HISTORY
    # -----------------------------------------------------

    temperatures = [
        row["temperature"]
        for row in validated_history
    ]

    vibrations = [
        row["vibration"]
        for row in validated_history
    ]

    power_values = [
        row["power_consumption"]
        for row in validated_history
    ]

    rpm_values = [
        row["rpm"]
        for row in validated_history
    ]

    # -----------------------------------------------------
    # 5. CALCULATE SENSOR TRENDS
    # -----------------------------------------------------

    temperature_trend = _calculate_trend(
        temperatures
    )

    vibration_trend = _calculate_trend(
        vibrations
    )

    power_trend = _calculate_trend(
        power_values
    )

    rpm_trend = _calculate_trend(
        rpm_values
    )

    # -----------------------------------------------------
    # 6. ENGINEERING HEALTH ASSESSMENT
    # -----------------------------------------------------

    health = evaluate_machine_health(
        temperature=latest_values["temperature"],
        vibration=latest_values["vibration"],
        power_consumption=(
            latest_values["power_consumption"]
        ),
        rpm=latest_values["rpm"],
    )

    # -----------------------------------------------------
    # 7. ANOMALY ANALYSIS
    # -----------------------------------------------------

    if anomaly_result is None:

        try:
            anomaly = analyze_machine_anomaly(
                db=db,
                machine_id=machine_id,
                history_limit=min(history_limit, 100),
                latest_telemetry=latest,
            )

        except ValueError as exc:

            # ML analysis may be unavailable when there
            # are insufficient historical training records.
            # Engineering health assessment must continue.

            anomaly = {
                "is_anomaly": False,
                "anomaly_score": None,
                "risk_level": "insufficient_data",
                "analysis_status": "insufficient_data",
                "message": str(exc),
            }

    else:
        anomaly = anomaly_result
        anomaly_telemetry_id = anomaly.get("telemetry_id")
        if (
            anomaly_telemetry_id is not None
            and int(anomaly_telemetry_id) != int(latest.id)
        ):
            raise ValueError(
                "Anomaly result telemetry does not match the maintenance snapshot."
            )

    # -----------------------------------------------------
    # 8. PROCESS ANOMALY RESULT
    # -----------------------------------------------------

    if not isinstance(anomaly, dict):
        raise ValueError(
            "Invalid anomaly assessment result."
        )

    raw_anomaly_score = anomaly.get("anomaly_score")

    anomaly_available = raw_anomaly_score is not None

    if anomaly_available:

        anomaly_score = float(raw_anomaly_score)

        if not math.isfinite(anomaly_score):
            raise ValueError(
                "Anomaly score must be a finite number."
            )

    else:
        # Compatibility value only.
        # This does not mean a measured anomaly score of zero.
        anomaly_score = 0.0

    risk_level = str(
        anomaly.get(
            "risk_level",
            "insufficient_data",
        )
    ).strip().lower()

    if risk_level not in VALID_RISK_LEVELS:
        risk_level = "insufficient_data"

    anomaly_detected = (
        bool(anomaly.get("is_anomaly", False))
        if anomaly_available
        else False
    )

    # -----------------------------------------------------
    # 9. COLLECT MAINTENANCE EVIDENCE
    # -----------------------------------------------------

    evidence: list[str] = []

    # Temperature evidence.
    if health.temperature_status == "critical":

        evidence.append(
            f"Temperature is critically high at "
            f"{latest_values['temperature']:.2f} deg C."
        )

    elif health.temperature_status == "warning":

        evidence.append(
            f"Temperature is elevated at "
            f"{latest_values['temperature']:.2f} deg C."
        )

    # Vibration evidence.
    if health.vibration_status == "critical":

        evidence.append(
            f"Vibration is critically high at "
            f"{latest_values['vibration']:.2f} mm/s."
        )

    elif health.vibration_status == "warning":

        evidence.append(
            f"Vibration is elevated at "
            f"{latest_values['vibration']:.2f} mm/s."
        )

    # Power consumption evidence.
    if health.power_status == "critical":

        evidence.append(
            f"Power consumption is critically high at "
            f"{latest_values['power_consumption']:.2f} kW."
        )

    elif health.power_status == "warning":

        evidence.append(
            f"Power consumption is elevated at "
            f"{latest_values['power_consumption']:.2f} kW."
        )

    # RPM evidence.
    if health.rpm_status == "warning":

        evidence.append(
            "RPM is outside the expected operating range "
            f"at {latest_values['rpm']:.0f} RPM."
        )

    # Statistical anomaly evidence.
    if anomaly_detected:

        evidence.append(
            "The anomaly detection model classified the "
            "latest telemetry as anomalous."
        )

    # Increasing trends.
    trend_labels = {
        "temperature_trend": (
            "Temperature is showing an increasing trend."
        ),
        "vibration_trend": (
            "Vibration is showing an increasing trend."
        ),
        "power_trend": (
            "Power consumption is showing an increasing trend."
        ),
        "rpm_trend": (
            "RPM is showing an increasing trend."
        ),
    }

    trend_results = {
        "temperature_trend": temperature_trend,
        "vibration_trend": vibration_trend,
        "power_trend": power_trend,
        "rpm_trend": rpm_trend,
    }

    for trend_name, trend_status in trend_results.items():

        if trend_status == "increasing":
            evidence.append(
                trend_labels[trend_name]
            )

    # Decreasing trends.
    if any(
        status == "decreasing"
        for status in trend_results.values()
    ):

        evidence.append(
            "One or more telemetry measurements are showing "
            "a decreasing trend."
        )

    # ML analysis unavailable.
    if not anomaly_available:

        evidence.append(
            "Statistical anomaly analysis is unavailable "
            "because there is insufficient telemetry history. "
            "Maintenance priority is based on engineering "
            "health checks."
        )

    # No engineering threshold breach.
    if not evidence:

        evidence.append(
            "No engineering threshold breaches, detected "
            "anomalies, or significant telemetry trends "
            "were identified in this assessment."
        )

    # -----------------------------------------------------
    # 10. DETERMINE MAINTENANCE PRIORITY
    # -----------------------------------------------------

    priority = _determine_priority(
        health_score=float(health.health_score),
        anomaly_score=anomaly_score,
        risk_level=risk_level,
        evidence_count=len(evidence),
    )

    # -----------------------------------------------------
    # 11. GENERATE MAINTENANCE RECOMMENDATION
    # -----------------------------------------------------

    recommendation = _build_recommendation(priority)

    # -----------------------------------------------------
    # 12. RETURN ASSESSMENT
    # -----------------------------------------------------

    return MaintenanceAssessment(
        machine_id=machine.id,
        machine_code=machine.machine_code,
        machine_name=machine.name,

        status=health.status,

        health_score=float(health.health_score),
        anomaly_score=anomaly_score,
        risk_level=risk_level,

        temperature=latest_values["temperature"],
        vibration=latest_values["vibration"],
        power_consumption=(
            latest_values["power_consumption"]
        ),
        rpm=latest_values["rpm"],

        temperature_trend=temperature_trend,
        vibration_trend=vibration_trend,
        power_trend=power_trend,
        rpm_trend=rpm_trend,

        maintenance_priority=priority,
        recommended_action=recommendation,
        evidence=evidence,

        telemetry_id=int(latest.id),
        telemetry_recorded_at=latest.recorded_at,

        assessed_at=datetime.utcnow(),
    )
