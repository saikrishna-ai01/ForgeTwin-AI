import sys
from pathlib import Path
from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[2]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.database import Base
from app.models.machine import Machine
from app.models.telemetry import Telemetry
from app.services.anomaly_service import (
    analyze_machine_anomaly,
    clear_anomaly_model_cache,
    _MODEL_CACHE,
    _MODEL_CACHE_LOCK,
)


@pytest.fixture(autouse=True)
def clear_cache():
    clear_anomaly_model_cache()
    yield
    clear_anomaly_model_cache()


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")

    Base.metadata.create_all(
        engine,
        tables=[
            Machine.__table__,
            Telemetry.__table__,
        ],
    )

    TestingSession = sessionmaker(bind=engine)
    session = TestingSession()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(
            engine,
            tables=[
                Telemetry.__table__,
                Machine.__table__,
            ],
        )
        engine.dispose()


@pytest.fixture
def machine(db):
    item = Machine(
        machine_code="TEST-ANOMALY-001",
        name="Anomaly Test Machine",
        machine_type="CNC",
        location="Test Plant",
        status="healthy",
        health_score=100.0,
    )

    db.add(item)
    db.commit()
    db.refresh(item)

    return item


def add_telemetry(db, machine, count=15):
    readings = []
    now = datetime.utcnow()

    for index in range(count):
        reading = Telemetry(
            machine_id=machine.id,
            temperature=70.0 + (index % 3),
            vibration=2.0 + (index % 2) * 0.1,
            power_consumption=13.0 + (index % 3) * 0.2,
            rpm=1750.0 + (index % 4) * 5,
            recorded_at=now + timedelta(seconds=index),
        )

        db.add(reading)
        readings.append(reading)

    db.commit()

    for reading in readings:
        db.refresh(reading)

    return readings


def test_anomaly_analysis_requires_ten_historical_records(
    db,
    machine,
):
    add_telemetry(db, machine, count=10)

    with pytest.raises(
        ValueError,
        match="At least 10 historical telemetry",
    ):
        analyze_machine_anomaly(
            db=db,
            machine_id=machine.id,
        )


def test_anomaly_analysis_returns_expected_fields(
    db,
    machine,
):
    readings = add_telemetry(db, machine, count=15)

    result = analyze_machine_anomaly(
        db=db,
        machine_id=machine.id,
    )

    expected_fields = {
        "machine_id",
        "telemetry_id",
        "recorded_at",
        "temperature",
        "vibration",
        "power_consumption",
        "rpm",
        "is_anomaly",
        "anomaly_score",
        "risk_level",
        "training_records",
    }

    assert expected_fields.issubset(result.keys())

    assert result["machine_id"] == machine.id
    assert result["telemetry_id"] == readings[-1].id
    assert result["training_records"] == 14

    assert isinstance(result["is_anomaly"], bool)
    assert 0.0 <= result["anomaly_score"] <= 100.0

    assert result["risk_level"] in (
        "normal",
        "warning",
        "critical",
    )


def test_latest_reading_is_excluded_from_training(
    db,
    machine,
):
    readings = add_telemetry(db, machine, count=15)

    result = analyze_machine_anomaly(
        db=db,
        machine_id=machine.id,
        latest_telemetry=readings[-1],
    )

    assert result["telemetry_id"] == readings[-1].id
    assert result["training_records"] == 14


def test_anomaly_analysis_respects_history_limit(
    db,
    machine,
):
    add_telemetry(db, machine, count=20)

    result = analyze_machine_anomaly(
        db=db,
        machine_id=machine.id,
        history_limit=11,
    )

    assert result["training_records"] == 10


def test_anomaly_analysis_detects_critical_engineering_values(
    db,
    machine,
):
    readings = add_telemetry(db, machine, count=15)

    latest = readings[-1]
    latest.temperature = 95.0
    latest.vibration = 9.0
    latest.power_consumption = 23.0
    latest.rpm = 1400.0

    db.commit()
    db.refresh(latest)

    result = analyze_machine_anomaly(
        db=db,
        machine_id=machine.id,
        latest_telemetry=latest,
    )

    assert result["is_anomaly"] is True
    assert result["risk_level"] == "critical"


def test_model_is_reused_for_same_machine(
    db,
    machine,
    monkeypatch,
):
    from ml.anomaly_detector import MachineAnomalyDetector

    readings = add_telemetry(db, machine, count=15)

    original_fit = MachineAnomalyDetector.fit
    fit_calls = []

    def tracked_fit(self, rows):
        fit_calls.append(len(rows))
        return original_fit(self, rows)

    monkeypatch.setattr(
        MachineAnomalyDetector,
        "fit",
        tracked_fit,
    )

    analyze_machine_anomaly(
        db=db,
        machine_id=machine.id,
        latest_telemetry=readings[-1],
    )

    analyze_machine_anomaly(
        db=db,
        machine_id=machine.id,
        latest_telemetry=readings[-1],
    )

    assert len(fit_calls) == 1


def test_cache_contains_separate_machine_entries(
    db,
    machine,
):
    add_telemetry(db, machine, count=15)

    analyze_machine_anomaly(
        db=db,
        machine_id=machine.id,
    )

    with _MODEL_CACHE_LOCK:
        assert (machine.id, 100) in _MODEL_CACHE


def test_expired_model_is_retrained(
    db,
    machine,
    monkeypatch,
):
    from app.services import anomaly_service

    readings = add_telemetry(db, machine, count=15)

    analyze_machine_anomaly(
        db=db,
        machine_id=machine.id,
        latest_telemetry=readings[-1],
    )

    monkeypatch.setattr(
        anomaly_service,
        "MODEL_CACHE_TTL_SECONDS",
        0,
    )

    analyze_machine_anomaly(
        db=db,
        machine_id=machine.id,
        latest_telemetry=readings[-1],
    )

    with _MODEL_CACHE_LOCK:
        assert (machine.id, 100) in _MODEL_CACHE
