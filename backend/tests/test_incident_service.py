from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models.incident import Incident
from app.models.machine import Machine
from app.models.telemetry import Telemetry
from app.services.incident_service import create_or_update_incident


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")

    Base.metadata.create_all(
        engine,
        tables=[
            Machine.__table__,
            Incident.__table__,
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
                Incident.__table__,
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
        status="warning",
        health_score=70.0,
    )

    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def telemetry(
    temperature=85.0,
    vibration=6.0,
    power_consumption=18.0,
    rpm=1700.0,
    machine_id=1,
):
    return SimpleNamespace(
        machine_id=machine_id,
        temperature=temperature,
        vibration=vibration,
        power_consumption=power_consumption,
        rpm=rpm,
    )


def add_healthy_readings(db, machine, count=3):
    readings = []
    now = datetime.utcnow()

    for index in range(count):
        reading = Telemetry(
            machine_id=machine.id,
            temperature=70.0,
            vibration=2.0,
            power_consumption=13.0,
            rpm=1750.0,
            recorded_at=now - timedelta(seconds=count - index),
        )
        db.add(reading)
        readings.append(reading)

    db.commit()
    for reading in readings:
        db.refresh(reading)
    return readings


def resolve_incident(db, incident):
    incident.status = "resolved"
    incident.resolved_at = datetime.utcnow()
    incident.recovery_confirmed_at = None
    db.commit()
    db.refresh(incident)


def test_creates_warning_incident(db, machine):
    incident = create_or_update_incident(db, machine, telemetry())

    assert incident is not None
    assert incident.machine_id == machine.id
    assert incident.severity == "warning"
    assert incident.status == "open"
    assert incident.health_score == machine.health_score
    assert db.query(Incident).count() == 1


def test_updates_existing_incident_instead_of_duplicating(db, machine):
    first = create_or_update_incident(db, machine, telemetry())

    updated_telemetry = telemetry(
        temperature=88.0,
        vibration=6.5,
        power_consumption=19.0,
        rpm=1750.0,
    )
    second = create_or_update_incident(db, machine, updated_telemetry)

    assert second is not None
    assert second.id == first.id
    assert second.temperature == 88.0
    assert second.vibration == 6.5
    assert second.power_consumption == 19.0
    assert second.rpm == 1750.0
    assert db.query(Incident).count() == 1


def test_severity_change_updates_existing_incident(db, machine):
    warning = create_or_update_incident(db, machine, telemetry())

    machine.status = "critical"
    machine.health_score = 40.0
    db.commit()

    critical = create_or_update_incident(
        db,
        machine,
        telemetry(
            temperature=100.0,
            vibration=9.0,
            power_consumption=25.0,
            rpm=1400.0,
        ),
    )

    db.refresh(warning)
    assert critical is not None
    assert critical.id == warning.id
    assert critical.severity == "critical"
    assert critical.status == "open"
    assert critical.temperature == 100.0
    assert db.query(Incident).count() == 1


def test_healthy_machine_does_not_auto_resolve_open_incident(db, machine):
    incident = create_or_update_incident(db, machine, telemetry())

    machine.status = "healthy"
    db.commit()

    result = create_or_update_incident(db, machine, telemetry())

    db.refresh(incident)
    assert result is None
    assert incident.status == "open"
    assert incident.resolved_at is None


def test_recovery_requires_three_consecutive_healthy_readings(db, machine):
    incident = create_or_update_incident(db, machine, telemetry())
    resolve_incident(db, incident)

    machine.status = "healthy"
    readings = add_healthy_readings(db, machine, count=2)

    create_or_update_incident(db, machine, readings[-1])
    db.refresh(incident)
    assert incident.recovery_confirmed_at is None

    third_reading = Telemetry(
        machine_id=machine.id,
        temperature=70.0,
        vibration=2.0,
        power_consumption=13.0,
        rpm=1750.0,
        recorded_at=datetime.utcnow() + timedelta(seconds=1),
    )
    db.add(third_reading)
    db.commit()
    db.refresh(third_reading)

    create_or_update_incident(db, machine, third_reading)
    db.refresh(incident)
    assert incident.recovery_confirmed_at is not None
    assert incident.status == "resolved"


def test_unhealthy_reading_breaks_consecutive_recovery_sequence(db, machine):
    incident = create_or_update_incident(db, machine, telemetry())
    resolve_incident(db, incident)

    machine.status = "healthy"
    add_healthy_readings(db, machine, count=2)

    # The newest persisted reading is warning, so the latest three are not
    # three consecutive healthy readings.
    interrupted = Telemetry(
        machine_id=machine.id,
        temperature=85.0,
        vibration=6.0,
        power_consumption=13.0,
        rpm=1750.0,
        recorded_at=datetime.utcnow() + timedelta(seconds=1),
    )
    db.add(interrupted)
    db.commit()
    db.refresh(interrupted)

    create_or_update_incident(db, machine, interrupted)
    db.refresh(incident)
    assert incident.recovery_confirmed_at is None


def test_new_incident_can_be_created_after_confirmed_recovery(db, machine):
    first = create_or_update_incident(db, machine, telemetry())
    resolve_incident(db, first)

    machine.status = "healthy"
    healthy_readings = add_healthy_readings(db, machine, count=3)
    create_or_update_incident(db, machine, healthy_readings[-1])
    db.refresh(first)
    assert first.recovery_confirmed_at is not None

    machine.status = "critical"
    machine.health_score = 10.0
    db.commit()

    second = create_or_update_incident(
        db,
        machine,
        telemetry(
            temperature=95.0,
            vibration=9.0,
            power_consumption=23.0,
            rpm=1400.0,
        ),
    )

    assert second is not None
    assert second.id != first.id
    assert second.status == "open"
    assert db.query(Incident).count() == 2


def test_operator_note_and_acknowledgement_are_preserved(db, machine):
    incident = create_or_update_incident(db, machine, telemetry())
    acknowledged_at = datetime.utcnow()
    incident.status = "acknowledged"
    incident.operator_note = "Inspect spindle bearing."
    incident.acknowledged_at = acknowledged_at
    db.commit()

    machine.status = "critical"
    machine.health_score = 40.0
    db.commit()

    updated = create_or_update_incident(
        db,
        machine,
        telemetry(temperature=95.0, vibration=8.0),
    )

    assert updated.id == incident.id
    assert updated.status == "acknowledged"
    assert updated.operator_note == "Inspect spindle bearing."
    assert updated.acknowledged_at == acknowledged_at


def test_duplicate_active_incidents_are_not_silently_resolved(db, machine):
    first = create_or_update_incident(db, machine, telemetry())

    duplicate = Incident(
        machine_id=machine.id,
        severity="warning",
        title="Existing duplicate",
        description="Pre-existing duplicate active record",
        temperature=84.0,
        vibration=6.0,
        power_consumption=18.0,
        rpm=1700.0,
        health_score=70.0,
        status="open",
    )
    db.add(duplicate)
    db.commit()
    db.refresh(duplicate)

    result = create_or_update_incident(db, machine, telemetry(temperature=89.0))

    db.refresh(first)
    db.refresh(duplicate)
    assert result is not None
    assert first.status == "open"
    assert duplicate.status == "open"
    assert db.query(Incident).filter(Incident.status == "open").count() == 2


def test_offline_machine_does_not_create_incident(db, machine):
    machine.status = "offline"
    db.commit()

    result = create_or_update_incident(db, machine, telemetry())

    assert result is None
    assert db.query(Incident).count() == 0


def test_unrecognized_status_does_not_create_incident(db, machine):
    machine.status = "maintenance"
    db.commit()

    result = create_or_update_incident(db, machine, telemetry())

    assert result is None
    assert db.query(Incident).count() == 0
