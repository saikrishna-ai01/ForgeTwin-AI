from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import math
import sys
import threading
import time

from sqlalchemy.orm import Session

from app.models.telemetry import Telemetry


# =========================================================
# PROJECT IMPORT CONFIGURATION
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[3]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.anomaly_detector import MachineAnomalyDetector


# =========================================================
# CONFIGURATION
# =========================================================

MINIMUM_TRAINING_RECORDS = 10
DEFAULT_HISTORY_LIMIT = 100

MODEL_CACHE_TTL_SECONDS = 300
MODEL_CACHE_MAX_SIZE = 128


# =========================================================
# CACHED MODEL STRUCTURE
# =========================================================

@dataclass
class CachedModel:
    detector: MachineAnomalyDetector

    # Monotonic time is used for reliable TTL calculations.
    trained_at_monotonic: float

    # UTC timestamp is used for API reporting.
    trained_at_utc: datetime

    # Exact number of rows used during detector.fit().
    training_records: int

    # Identifies the newest telemetry record in the
    # training dataset.
    training_latest_telemetry_id: int | None


_MODEL_CACHE: OrderedDict[
    tuple[int, int],
    CachedModel,
] = OrderedDict()

_MODEL_CACHE_LOCK = threading.Lock()


# =========================================================
# CACHE MANAGEMENT
# =========================================================

def clear_anomaly_model_cache() -> None:
    """
    Clear all cached anomaly detection models.

    Useful after changing detector configuration,
    preprocessing, or model implementation.
    """

    with _MODEL_CACHE_LOCK:
        _MODEL_CACHE.clear()


def get_anomaly_model_cache_info() -> dict:
    """
    Return cache information for diagnostics.

    Does not expose model internals or telemetry values.
    """

    current_time = time.monotonic()

    with _MODEL_CACHE_LOCK:
        entries = []

        for cache_key, cached in _MODEL_CACHE.items():
            age = max(
                0.0,
                current_time - cached.trained_at_monotonic,
            )

            entries.append({
                "machine_id": cache_key[0],
                "history_limit": cache_key[1],
                "training_records": cached.training_records,
                "training_latest_telemetry_id": (
                    cached.training_latest_telemetry_id
                ),
                "trained_at": cached.trained_at_utc.isoformat(),
                "model_age_seconds": round(age, 2),
                "expired": age >= MODEL_CACHE_TTL_SECONDS,
            })

        return {
            "cache_entries": len(entries),
            "maximum_cache_entries": MODEL_CACHE_MAX_SIZE,
            "cache_ttl_seconds": MODEL_CACHE_TTL_SECONDS,
            "models": entries,
        }


# =========================================================
# MODEL TRAINING AND CACHE RETRIEVAL
# =========================================================

def _get_or_train_detector(
    machine_id: int,
    history_limit: int,
    training_rows: list[dict],
    training_latest_telemetry_id: int | None,
) -> CachedModel:
    """
    Reuse a recently trained Isolation Forest model.

    Retrain when:
    - No cached model exists.
    - The cached model has expired.

    Cache entries are isolated by machine and history limit.

    The returned CachedModel contains the actual training
    metadata, including the exact number of records used.
    """

    cache_key = (machine_id, history_limit)
    current_time = time.monotonic()

    with _MODEL_CACHE_LOCK:

        cached = _MODEL_CACHE.get(cache_key)

        if cached is not None:

            model_age = (
                current_time - cached.trained_at_monotonic
            )

            if model_age < MODEL_CACHE_TTL_SECONDS:

                _MODEL_CACHE.move_to_end(cache_key)

                return cached

            # Remove expired model.
            del _MODEL_CACHE[cache_key]

        # -------------------------------------------------
        # TRAIN A NEW MODEL
        # -------------------------------------------------

        detector = MachineAnomalyDetector()

        detector.fit(training_rows)

        trained_model = CachedModel(
            detector=detector,
            trained_at_monotonic=time.monotonic(),
            trained_at_utc=datetime.now(timezone.utc),
            training_records=len(training_rows),
            training_latest_telemetry_id=(
                training_latest_telemetry_id
            ),
        )

        _MODEL_CACHE[cache_key] = trained_model

        _MODEL_CACHE.move_to_end(cache_key)

        # Enforce maximum cache size.
        while len(_MODEL_CACHE) > MODEL_CACHE_MAX_SIZE:
            _MODEL_CACHE.popitem(last=False)

        return trained_model


# =========================================================
# TELEMETRY VALIDATION
# =========================================================

def _build_feature_row(record: Telemetry) -> dict:
    """
    Convert telemetry into the detector's feature format.

    Reject invalid or non-finite sensor values before
    model training or prediction.
    """

    row = {
        "temperature": float(record.temperature),
        "vibration": float(record.vibration),
        "power_consumption": float(record.power_consumption),
        "rpm": float(record.rpm),
    }

    for feature_name, value in row.items():

        if not math.isfinite(value):
            raise ValueError(
                f"Invalid telemetry value for {feature_name}."
            )

    return row


# =========================================================
# ANOMALY ANALYSIS
# =========================================================

def analyze_machine_anomaly(
    db: Session,
    machine_id: int,
    history_limit: int = DEFAULT_HISTORY_LIMIT,
    latest_telemetry: Telemetry | None = None,
) -> dict:
    """
    Analyze machine telemetry using a cached Isolation Forest.

    The evaluated telemetry reading is excluded from training.

    The model is reused for up to five minutes. The response
    explicitly reports the actual model training metadata.

    The anomaly score is diagnostic, not failure probability.
    """

    if history_limit < 1:
        raise ValueError(
            "history_limit must be greater than zero."
        )

    if machine_id < 1:
        raise ValueError(
            "machine_id must be greater than zero."
        )

    # -----------------------------------------------------
    # 1. FETCH TELEMETRY
    # -----------------------------------------------------

    telemetry_records = (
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

    if not telemetry_records:
        raise ValueError(
            "No telemetry available for anomaly analysis."
        )

    # -----------------------------------------------------
    # 2. SELECT EVALUATED TELEMETRY
    # -----------------------------------------------------

    if latest_telemetry is None:
        latest_telemetry = telemetry_records[0]

    latest = latest_telemetry

    if latest.machine_id != machine_id:
        raise ValueError(
            "The supplied telemetry does not belong "
            "to the requested machine."
        )

    # -----------------------------------------------------
    # 3. PREPARE HISTORICAL TRAINING RECORDS
    # -----------------------------------------------------

    # Never train the model using the reading being evaluated.
    # Only strictly earlier timestamps are accepted.

    training_records = [
        record
        for record in telemetry_records
        if (
            record.id != latest.id
            and record.recorded_at < latest.recorded_at
        )
    ]

    # Chronological order: oldest to newest.
    training_records.reverse()

    if len(training_records) < MINIMUM_TRAINING_RECORDS:
        raise ValueError(
            f"At least {MINIMUM_TRAINING_RECORDS} historical "
            "telemetry records are required for anomaly analysis, "
            f"but only {len(training_records)} are available."
        )

    # -----------------------------------------------------
    # 4. BUILD AND VALIDATE TRAINING DATA
    # -----------------------------------------------------

    training_rows = [
        _build_feature_row(record)
        for record in training_records
    ]

    training_latest_telemetry_id = (
        training_records[-1].id
    )

    # -----------------------------------------------------
    # 5. GET CACHED MODEL OR TRAIN
    # -----------------------------------------------------

    cached_model = _get_or_train_detector(
        machine_id=machine_id,
        history_limit=history_limit,
        training_rows=training_rows,
        training_latest_telemetry_id=(
            training_latest_telemetry_id
        ),
    )

    detector = cached_model.detector

    model_age_seconds = max(
        0.0,
        time.monotonic() - cached_model.trained_at_monotonic,
    )

    # -----------------------------------------------------
    # 6. VALIDATE AND PREDICT LATEST TELEMETRY
    # -----------------------------------------------------

    latest_features = _build_feature_row(latest)

    result = detector.predict(
        temperature=latest_features["temperature"],
        vibration=latest_features["vibration"],
        power_consumption=(
            latest_features["power_consumption"]
        ),
        rpm=latest_features["rpm"],
    )

    # -----------------------------------------------------
    # 7. RETURN ANALYSIS
    # -----------------------------------------------------

    return {
        "machine_id": int(machine_id),

        "telemetry_id": int(latest.id),
        "recorded_at": latest.recorded_at,

        "temperature": latest_features["temperature"],
        "vibration": latest_features["vibration"],
        "power_consumption": (
            latest_features["power_consumption"]
        ),
        "rpm": latest_features["rpm"],

        "is_anomaly": bool(result.is_anomaly),
        "anomaly_score": float(result.anomaly_score),
        "risk_level": str(result.risk_level),

        # Actual number used to train the cached model.
        "training_records": cached_model.training_records,

        # Number currently available for training.
        "available_training_records": len(training_rows),

        # Model lifecycle metadata.
        "model_trained_at": (
            cached_model.trained_at_utc.isoformat()
        ),
        "model_age_seconds": round(
            model_age_seconds,
            2,
        ),
        "model_cache_ttl_seconds": (
            MODEL_CACHE_TTL_SECONDS
        ),
        "model_training_latest_telemetry_id": (
            cached_model.training_latest_telemetry_id
        ),
        "model_is_cached": (
            model_age_seconds > 0.1
        ),
    }
