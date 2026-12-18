import random
import time
import json
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import URLError, HTTPError


API_BASE = "http://127.0.0.1:8001"
INTERVAL_SECONDS = 10

MACHINES = [
    {
        "id": 1,
        "name": "CNC Turning Machine",
        "temperature": (67, 71),
        "vibration": (2.6, 3.2),
        "power": (13.8, 15.0),
        "rpm": (1740, 1780),
    },
    {
        "id": 2,
        "name": "Hydraulic Press",
        "temperature": (71, 75),
        "vibration": (2.9, 3.5),
        "power": (14.5, 15.8),
        "rpm": (1780, 1830),
    },
    {
        "id": 3,
        "name": "Conveyor Drive Motor",
        "temperature": (64, 69),
        "vibration": (2.4, 3.0),
        "power": (13.0, 14.0),
        "rpm": (1690, 1740),
    },
    {
        "id": 4,
        "name": "Industrial Air Compressor",
        "temperature": (84, 87),
        "vibration": (5.7, 6.4),
        "power": (15.0, 16.5),
        "rpm": (1720, 1780),
    },
    {
        "id": 5,
        "name": "Robotic Assembly Arm",
        "temperature": (92, 95),
        "vibration": (7.5, 8.5),
        "power": (21.0, 23.0),
        "rpm": (1750, 1810),
    },
]


def random_reading(machine):
    return {
        "temperature": round(
            random.uniform(*machine["temperature"]), 2
        ),
        "vibration": round(
            random.uniform(*machine["vibration"]), 2
        ),
        "power_consumption": round(
            random.uniform(*machine["power"]), 2
        ),
        "rpm": round(
            random.uniform(*machine["rpm"]), 2
        ),
    }


def send_telemetry(machine):
    readings = random_reading(machine)

    url = (
        f"{API_BASE}/telemetry/{machine['id']}?"
        f"{urlencode(readings)}"
    )

    request = Request(url, method="POST")

    with urlopen(request, timeout=5) as response:
        result = json.loads(response.read().decode("utf-8"))

    return readings, result


def run_simulator():
    print("=" * 60)
    print("FORGETWIN AI - LIVE TELEMETRY SIMULATOR")
    print("=" * 60)
    print(f"API: {API_BASE}")
    print(f"Interval: {INTERVAL_SECONDS} seconds")
    print("Press CTRL+C to stop.")
    print()

    cycle = 0

    while True:
        cycle += 1
        print(f"\nCYCLE {cycle}")
        print("-" * 60)

        cycle_start = time.time()

        for machine in MACHINES:
            try:
                readings, result = send_telemetry(machine)

                print(
                    f"[OK] {machine['name']} | "
                    f"Temperature: {readings['temperature']} C | "
                    f"Vibration: {readings['vibration']} | "
                    f"Health data saved | "
                    f"Telemetry ID: {result['id']}"
                )

            except HTTPError as exc:
                print(
                    f"[HTTP ERROR] {machine['name']}: "
                    f"{exc.code} {exc.reason}"
                )

            except URLError as exc:
                print(
                    f"[CONNECTION ERROR] {machine['name']}: {exc}"
                )

            except Exception as exc:
                print(
                    f"[ERROR] {machine['name']}: {exc}"
                )

        elapsed = time.time() - cycle_start
        remaining = max(0, INTERVAL_SECONDS - elapsed)

        print(f"\nCycle {cycle} completed.")
        print(f"Next readings in {remaining:.1f} seconds.")

        time.sleep(remaining)


if __name__ == "__main__":
    try:
        run_simulator()
    except KeyboardInterrupt:
        print("\nTelemetry simulator stopped.")
