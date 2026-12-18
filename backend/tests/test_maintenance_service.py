from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models.machine import Machine
from app.models.telemetry import Telemetry
from app.services.maintenance_service import (
    _calculate_trend,
    _determine_priority,
    _build_recommendation,
    assess_machine_maintenance,
)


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
        machine_code="TEST-CNC-001",
        name="Test CNC Machine",
        machine_type="CNC",
        location="Test Plant",
        status="healthy",
        health_score=100.0,
    )

    db.add(item)
    db.commit()
    db.refresh(item)

    return item


def add_readings(db, machine, count=10):
    readings = []
    now = datetime.utcnow()

    for index in range(count):
        reading = Telemetry(
            machine_id=machine.id,
            temperature=70.0,
            vibration=2.0,
            power_consumption=13.0,
            rpm=1750.0,
            recorded_at=now + timedelta(seconds=index),
        )

        db.add(reading)
        readings.append(reading)

    db.commit()

    for reading in readings:
        db.refresh(reading)

    return readings


def test_increasing_trend():
    assert _calculate_trend(
        [10.0, 10.0, 12.0, 12.0]
    ) == "increasing"


def test_decreasing_trend():
    assert _calculate_trend(
        [12.0, 12.0, 10.0, 10.0]
    ) == "decreasing"


def test_stable_trend():
    assert _calculate_trend(
        [10.0, 10.0, 10.0, 10.0]
    ) == "stable"


def test_insufficient_trend_data():
    assert _calculate_trend(
        [10.0, 11.0, 12.0]
    ) == "insufficient_data"


@pytest.mark.parametrize(
    "health_score,risk_level,expected",
    [
        (40.0, "normal", "critical"),
        (95.0, "critical", "critical"),
        (75.0, "normal", "high"),
        (95.0, "warning", "high"),
        (85.0, "normal", "medium"),
        (95.0, "normal", "low"),
    ],
)
def test_maintenance_priority(
    health_score,
    risk_level,
    expected,
):
    assert _determine_priority(
        health_score=health_score,
        anomaly_score=0.0,
        risk_level=risk_level,
    ) == expected


def test_high_anomaly_score_alone_does_not_create_critical_priority():
    assert _determine_priority(
        health_score=95.0,
        anomaly_score=90.0,
        risk_level="normal",
    ) == "low"


@pytest.mark.parametrize(
    "priority",
    ["critical", "high", "medium", "low"],
)
def test_recommendation_is_generated(priority):
    recommendation = _build_recommendation(priority)

    assert isinstance(recommendation, str)
    assert len(recommendation) > 20


def test_unknown_machine_raises_error(db):
    with pytest.raises(ValueError, match="Machine not found"):
        assess_machine_maintenance(
            db=db,
            machine_id=999,
        )


def test_missing_telemetry_raises_error(db, machine):
    with pytest.raises(
        ValueError,
        match="No telemetry available",
    ):
        assess_machine_maintenance(
            db=db,
            machine_id=machine.id,
        )


def test_assessment_works_with_insufficient_anomaly_history(
    db,
    machine,
):
    readings = add_readings(db, machine, count=3)

    result = assess_machine_maintenance(
        db=db,
        machine_id=machine.id,
        latest_telemetry=readings[-1],
    )

    assert result.machine_id == machine.id
    assert result.health_score == 100.0
    assert result.risk_level == "insufficient_data"
    assert result.maintenance_priority == "low"
    assert result.anomaly_score == 0.0

    assert any(
        "insufficient telemetry history" in item
        for item in result.evidence
    )


def test_assessment_uses_supplied_anomaly_result(
    db,
    machine,
):
    readings = add_readings(db, machine, count=10)

    anomaly = {
        "is_anomaly": True,
        "anomaly_score": 55.0,
        "risk_level": "warning",
    }

    result = assess_machine_maintenance(
        db=db,
        machine_id=machine.id,
        latest_telemetry=readings[-1],
        anomaly_result=anomaly,
    )

    assert result.anomaly_score == 55.0
    assert result.risk_level == "warning"
    assert result.maintenance_priority == "high"

    assert any(
        "classified the latest telemetry as anomalous" in item
        for item in result.evidence
    )


def test_critical_engineering_condition_gets_critical_priority(
    db,
    machine,
):
    readings = add_readings(db, machine, count=3)

    latest = readings[-1]
    latest.temperature = 95.0
    latest.vibration = 9.0
    latest.power_consumption = 23.0

    db.commit()
    db.refresh(latest)

    anomaly = {
        "is_anomaly": False,
        "anomaly_score": None,
        "risk_level": "insufficient_data",
    }

    result = assess_machine_maintenance(
        db=db,
        machine_id=machine.id,
        latest_telemetry=latest,
        anomaly_result=anomaly,
    )

    assert result.status == "critical"
    assert result.maintenance_priority == "critical"
    assert result.anomaly_score == 0.0
