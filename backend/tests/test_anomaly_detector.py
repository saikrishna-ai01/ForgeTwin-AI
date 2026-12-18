import sys
from pathlib import Path

import pytest

# Add the project root to Python's import path.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.anomaly_detector import MachineAnomalyDetector


@pytest.fixture
def normal_telemetry():
    return [
        {
            "temperature": 70.0 + (i % 3),
            "vibration": 2.0 + (i % 2) * 0.1,
            "power_consumption": 13.0 + (i % 3) * 0.2,
            "rpm": 1750.0 + (i % 4) * 5,
        }
        for i in range(30)
    ]


def test_detector_requires_minimum_training_records():
    detector = MachineAnomalyDetector()

    with pytest.raises(ValueError, match="At least 10"):
        detector.fit([
            {
                "temperature": 70.0,
                "vibration": 2.0,
                "power_consumption": 13.0,
                "rpm": 1750.0,
            }
        ])


def test_detector_rejects_non_finite_training_values():
    detector = MachineAnomalyDetector()

    records = [
        {
            "temperature": 70.0,
            "vibration": 2.0,
            "power_consumption": 13.0,
            "rpm": 1750.0,
        }
        for _ in range(10)
    ]

    records[0]["temperature"] = float("nan")

    with pytest.raises(ValueError, match="finite numeric"):
        detector.fit(records)


def test_detector_requires_training_before_prediction():
    detector = MachineAnomalyDetector()

    with pytest.raises(RuntimeError, match="not been fitted"):
        detector.predict(
            temperature=70.0,
            vibration=2.0,
            power_consumption=13.0,
            rpm=1750.0,
        )


def test_detector_trains_successfully(normal_telemetry):
    detector = MachineAnomalyDetector()

    detector.fit(normal_telemetry)

    assert detector.is_fitted is True


def test_detector_returns_valid_prediction(normal_telemetry):
    detector = MachineAnomalyDetector()

    detector.fit(normal_telemetry)

    result = detector.predict(
        temperature=70.0,
        vibration=2.0,
        power_consumption=13.0,
        rpm=1750.0,
    )

    assert isinstance(result.is_anomaly, bool)
    assert 0.0 <= result.anomaly_score <= 100.0
    assert result.risk_level in (
        "normal",
        "warning",
        "critical",
    )


def test_critical_engineering_threshold_overrides_model(
    normal_telemetry,
):
    detector = MachineAnomalyDetector()
    detector.fit(normal_telemetry)

    result = detector.predict(
        temperature=95.0,
        vibration=9.0,
        power_consumption=23.0,
        rpm=1400.0,
    )

    assert result.is_anomaly is True
    assert result.risk_level == "critical"


def test_warning_engineering_threshold(normal_telemetry):
    detector = MachineAnomalyDetector()
    detector.fit(normal_telemetry)

    result = detector.predict(
        temperature=85.0,
        vibration=2.0,
        power_consumption=13.0,
        rpm=1750.0,
    )

    assert result.is_anomaly is True
    assert result.risk_level == "warning"


def test_invalid_contamination_is_rejected():
    with pytest.raises(ValueError, match="contamination"):
        MachineAnomalyDetector(contamination=0.8)


def test_invalid_critical_score_threshold_is_rejected():
    with pytest.raises(
        ValueError,
        match="critical_score_threshold",
    ):
        MachineAnomalyDetector(
            critical_score_threshold=120.0
        )


def test_detector_rejects_non_finite_prediction(
    normal_telemetry,
):
    detector = MachineAnomalyDetector()
    detector.fit(normal_telemetry)

    with pytest.raises(ValueError, match="finite numeric"):
        detector.predict(
            temperature=float("nan"),
            vibration=2.0,
            power_consumption=13.0,
            rpm=1750.0,
        )
