import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ml.anomaly_detector import MachineAnomalyDetector


def make_normal_rows(count=30):
    return [
        {
            "temperature": 70 + (i % 3) * 0.2,
            "vibration": 3 + (i % 3) * 0.05,
            "power_consumption": 12 + (i % 3) * 0.1,
            "rpm": 1750 + (i % 3),
        }
        for i in range(count)
    ]


def test_detector_rejects_insufficient_training_data():
    detector = MachineAnomalyDetector()
    try:
        detector.fit(make_normal_rows(9))
        assert False, "Expected ValueError for fewer than 10 records"
    except ValueError:
        pass


def test_detector_rejects_non_finite_training_data():
    rows = make_normal_rows()
    rows[0]["temperature"] = float("nan")
    detector = MachineAnomalyDetector()
    try:
        detector.fit(rows)
        assert False, "Expected ValueError for NaN telemetry"
    except ValueError as exc:
        assert "finite" in str(exc)


def test_critical_temperature_forces_critical_risk():
    detector = MachineAnomalyDetector()
    detector.fit(make_normal_rows())
    result = detector.predict(95, 3, 12, 1750)
    assert result.is_anomaly is True
    assert result.risk_level == "critical"


def test_critical_vibration_forces_critical_risk():
    detector = MachineAnomalyDetector()
    detector.fit(make_normal_rows())
    result = detector.predict(70, 8, 12, 1750)
    assert result.is_anomaly is True
    assert result.risk_level == "critical"


def test_critical_power_forces_critical_risk():
    detector = MachineAnomalyDetector()
    detector.fit(make_normal_rows())
    result = detector.predict(70, 3, 21, 1750)
    assert result.is_anomaly is True
    assert result.risk_level == "critical"


def test_warning_temperature_forces_warning_risk():
    detector = MachineAnomalyDetector()
    detector.fit(make_normal_rows())
    result = detector.predict(85, 3, 12, 1750)
    assert result.is_anomaly is True
    assert result.risk_level == "warning"


def test_anomaly_score_is_bounded():
    detector = MachineAnomalyDetector()
    detector.fit(make_normal_rows())
    result = detector.predict(70, 3, 12, 1750)
    assert 0 <= result.anomaly_score <= 100

def test_critical_reading_remains_critical_with_mixed_training_history():
    rows = make_normal_rows(30)
    rows.extend([
        {
            "temperature": 95.0,
            "vibration": 8.0,
            "power_consumption": 22.0,
            "rpm": 1250.0,
        }
        for _ in range(5)
    ])

    detector = MachineAnomalyDetector()
    detector.fit(rows)

    result = detector.predict(95, 8, 22, 1250)

    # Engineering limits must override statistical classification.
    assert result.is_anomaly is True
    assert result.risk_level == "critical"
