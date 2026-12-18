from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.api.incidents import router
from app.models.machine import Machine
from app.models.incident import Incident


# ============================================================
# TEST HELPERS
# ============================================================

def incident_payload(response):
    """Extract the incident from the PATCH API response."""
    data = response.json()
    return data["incident"]


# ============================================================
# ISOLATED TEST DATABASE AND API CLIENT
# ============================================================

@pytest.fixture
def api():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(
        bind=engine,
        tables=[
            Machine.__table__,
            Incident.__table__,
        ],
    )

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client, TestingSessionLocal

    app.dependency_overrides.clear()

    Base.metadata.drop_all(
        bind=engine,
        tables=[
            Incident.__table__,
            Machine.__table__,
        ],
    )

    engine.dispose()


# ============================================================
# TEST INCIDENT FIXTURE
# ============================================================

@pytest.fixture
def incident_id(api):
    _, TestingSessionLocal = api

    db = TestingSessionLocal()

    machine = Machine(
        machine_code="TEST-001",
        name="API Test Machine",
        machine_type="Compressor",
        location="Test Facility",
        status="warning",
        health_score=70.0,
    )

    db.add(machine)
    db.flush()

    incident = Incident(
        machine_id=machine.id,
        severity="warning",
        title="Test Incident",
        description="Incident created for API testing.",
        temperature=85.0,
        vibration=5.5,
        power_consumption=16.0,
        rpm=1750.0,
        health_score=70.0,
        status="open",
    )

    db.add(incident)
    db.commit()

    result_id = incident.id

    db.close()

    return result_id


# ============================================================
# TEST 1: OPEN -> ACKNOWLEDGED
# ============================================================

def test_open_to_acknowledged(api, incident_id):
    client, _ = api

    response = client.patch(
        f"/incidents/{incident_id}/status",
        json={
            "status": "acknowledged",
            "operator_note": "Inspection accepted.",
        },
    )

    assert response.status_code == 200

    data = incident_payload(response)

    assert data["status"] == "acknowledged"
    assert data["operator_note"] == "Inspection accepted."
    assert data["acknowledged_at"] is not None


# ============================================================
# TEST 2: ACKNOWLEDGED -> IN_PROGRESS
# ============================================================

def test_acknowledged_to_in_progress(api, incident_id):
    client, _ = api

    first_response = client.patch(
        f"/incidents/{incident_id}/status",
        json={"status": "acknowledged"},
    )

    assert first_response.status_code == 200

    response = client.patch(
        f"/incidents/{incident_id}/status",
        json={"status": "in_progress"},
    )

    assert response.status_code == 200

    data = incident_payload(response)

    assert data["status"] == "in_progress"


# ============================================================
# TEST 3: IN_PROGRESS -> RESOLVED
# ============================================================

def test_in_progress_to_resolved(api, incident_id):
    client, _ = api

    acknowledge_response = client.patch(
        f"/incidents/{incident_id}/status",
        json={"status": "acknowledged"},
    )

    assert acknowledge_response.status_code == 200

    progress_response = client.patch(
        f"/incidents/{incident_id}/status",
        json={"status": "in_progress"},
    )

    assert progress_response.status_code == 200

    response = client.patch(
        f"/incidents/{incident_id}/status",
        json={"status": "resolved"},
    )

    assert response.status_code == 200

    data = incident_payload(response)

    assert data["status"] == "resolved"
    assert data["resolved_at"] is not None
    assert data["recovery_confirmed_at"] is None


# ============================================================
# TEST 4: REPEATED RESOLVE PRESERVES TIMESTAMPS
# ============================================================

def test_repeated_resolve_preserves_timestamps(
    api,
    incident_id,
):
    client, TestingSessionLocal = api

    first_response = client.patch(
        f"/incidents/{incident_id}/status",
        json={"status": "resolved"},
    )

    assert first_response.status_code == 200

    first_data = incident_payload(first_response)

    original_resolved_at = first_data["resolved_at"]

    assert original_resolved_at is not None

    # Simulate recovery confirmation in isolated SQLite.
    recovery_time = datetime(2026, 11, 29, 18, 39, 17)

    db = TestingSessionLocal()

    incident = db.get(Incident, incident_id)

    assert incident is not None

    incident.recovery_confirmed_at = recovery_time

    db.commit()
    db.close()

    # Repeating Resolve must not reset either timestamp.
    second_response = client.patch(
        f"/incidents/{incident_id}/status",
        json={"status": "resolved"},
    )

    assert second_response.status_code == 200

    second_data = incident_payload(second_response)

    assert second_data["status"] == "resolved"
    assert second_data["resolved_at"] == original_resolved_at
    assert second_data["recovery_confirmed_at"] is not None

    returned_recovery_time = datetime.fromisoformat(
        second_data["recovery_confirmed_at"]
    )

    assert returned_recovery_time == recovery_time


# ============================================================
# TEST 5: RESOLVED INCIDENT CANNOT BE REOPENED
# ============================================================

def test_resolved_incident_cannot_be_reopened(
    api,
    incident_id,
):
    client, _ = api

    resolve_response = client.patch(
        f"/incidents/{incident_id}/status",
        json={"status": "resolved"},
    )

    assert resolve_response.status_code == 200

    response = client.patch(
        f"/incidents/{incident_id}/status",
        json={"status": "open"},
    )

    assert response.status_code == 409
    assert response.json()["detail"]


# ============================================================
# TEST 6: OPERATOR NOTE IS PRESERVED
# ============================================================

def test_operator_note_is_preserved_when_omitted(
    api,
    incident_id,
):
    client, _ = api

    first_response = client.patch(
        f"/incidents/{incident_id}/status",
        json={
            "status": "acknowledged",
            "operator_note": "Initial inspection started.",
        },
    )

    assert first_response.status_code == 200

    response = client.patch(
        f"/incidents/{incident_id}/status",
        json={"status": "in_progress"},
    )

    assert response.status_code == 200

    data = incident_payload(response)

    assert data["operator_note"] == "Initial inspection started."


# ============================================================
# TEST 7: GET ALL INCIDENTS INCLUDES RESOLVED INCIDENTS
# ============================================================

def test_get_all_incidents_includes_resolved(
    api,
    incident_id,
):
    client, _ = api

    resolve_response = client.patch(
        f"/incidents/{incident_id}/status",
        json={"status": "resolved"},
    )

    assert resolve_response.status_code == 200

    response = client.get("/incidents/")

    assert response.status_code == 200

    incidents = response.json()

    assert isinstance(incidents, list)

    assert any(
        item["id"] == incident_id
        and item["status"] == "resolved"
        for item in incidents
    )


# ============================================================
# TEST 8: MISSING INCIDENT RETURNS 404
# ============================================================

def test_missing_incident_returns_404(api):
    client, _ = api

    response = client.get("/incidents/999999")

    assert response.status_code == 404


# ============================================================
# TEST 9: INVALID STATUS RETURNS 422
# ============================================================

def test_invalid_status_returns_422(api, incident_id):
    client, _ = api

    response = client.patch(
        f"/incidents/{incident_id}/status",
        json={"status": "invalid_status"},
    )

    assert response.status_code == 422
