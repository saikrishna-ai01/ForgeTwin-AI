
import argparse
import random
import time

import requests


BASE_API_URL = "http://127.0.0.1:8001/telemetry"


def generate_normal_telemetry():
    return {
        "temperature": round(random.uniform(65.0, 75.0), 2),
        "vibration": round(random.uniform(2.0, 4.0), 2),
        "power_consumption": round(random.uniform(10.0, 16.0), 2),
        "rpm": random.randint(1700, 1900),
    }


def generate_warning_telemetry():
    return {
        "temperature": round(random.uniform(81.0, 88.0), 2),
        "vibration": round(random.uniform(5.2, 6.8), 2),
        "power_consumption": round(random.uniform(17.2, 19.5), 2),
        "rpm": random.randint(1550, 1690),
    }


def generate_critical_telemetry():
    return {
        "temperature": round(random.uniform(91.0, 100.0), 2),
        "vibration": round(random.uniform(8.0, 10.0), 2),
        "power_consumption": round(random.uniform(21.0, 25.0), 2),
        "rpm": random.choice([
            random.randint(1200, 1450),
            random.randint(2050, 2300),
        ]),
    }


def generate_telemetry(mode):
    generators = {
        "normal": generate_normal_telemetry,
        "warning": generate_warning_telemetry,
        "critical": generate_critical_telemetry,
    }
    return generators[mode]()


def send_telemetry(machine_id, mode):
    data = generate_telemetry(mode)
    url = f"{BASE_API_URL}/{machine_id}"

    response = requests.post(
        url,
        params=data,
        timeout=10,
    )
    response.raise_for_status()

    result = response.json()

    print(
        f"[{mode.upper()}] Machine ID: {machine_id} | "
        f"Temp: {result['temperature']} C | "
        f"Vibration: {result['vibration']} mm/s | "
        f"Power: {result['power_consumption']} kW | "
        f"RPM: {result['rpm']}"
    )


def parse_arguments():
    parser = argparse.ArgumentParser(
        description="ForgeTwin AI - Machine Telemetry Simulator"
    )
    parser.add_argument(
        "--mode",
        choices=["normal", "warning", "critical"],
        default="normal",
        help="Machine operating condition",
    )
    parser.add_argument(
        "--machine-id",
        type=int,
        choices=[1, 7],
        default=1,
        help="Machine database ID: 1 for CNC001, 7 for CNC002",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_arguments()

    machine_name = {1: "CNC001", 7: "CNC002"}[args.machine_id]

    print("ForgeTwin AI - Telemetry Simulator")
    print(f"Machine: {machine_name} (ID: {args.machine_id})")
    print(f"Operating mode: {args.mode.upper()}")
    print("Sending telemetry every 5 seconds...")
    print("Press CTRL+C to stop.\n")

    while True:
        try:
            send_telemetry(args.machine_id, args.mode)
            time.sleep(5)
        except requests.RequestException as error:
            print(f"API connection error: {error}")
            time.sleep(5)
        except KeyboardInterrupt:
            print("\nTelemetry simulator stopped.")
            break
