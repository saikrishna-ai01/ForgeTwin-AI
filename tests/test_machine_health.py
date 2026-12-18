import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.machine_health import evaluate_machine_health


def test_normal_telemetry_is_healthy():
    result = evaluate_machine_health(70, 3, 12, 1750)
    assert result.health_score == 100
    assert result.status == "healthy"


def test_warning_temperature_reduces_health_score():
    result = evaluate_machine_health(85, 3, 12, 1750)
    assert result.temperature_status == "warning"
    assert result.health_score == 85
    assert result.status == "healthy"


def test_critical_temperature_reduces_health_score():
    result = evaluate_machine_health(95, 3, 12, 1750)
    assert result.temperature_status == "critical"
    assert result.health_score == 70
    assert result.status == "warning"


def test_critical_temperature_and_vibration_produce_critical_health():
    result = evaluate_machine_health(95, 8, 12, 1750)
    assert result.temperature_status == "critical"
    assert result.vibration_status == "critical"
    assert result.health_score == 40
    assert result.status == "critical"


def test_out_of_range_rpm_reduces_health_score():
    result = evaluate_machine_health(70, 3, 12, 1400)
    assert result.rpm_status == "warning"
    assert result.health_score == 90
    assert result.status == "healthy"
