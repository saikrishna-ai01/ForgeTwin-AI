from datetime import datetime, timedelta

from app.core.database import SessionLocal, init_db
from app.models.machine import Machine
from app.models.telemetry import Telemetry
from app.models.incident import Incident
from app.services.machine_health import evaluate_machine_health
from app.services.incident_service import create_or_update_incident


MACHINE_CONFIG = [
    {
        "machine_code": "CNC-001",
        "name": "CNC Turning Machine",
        "machine_type": "CNC Lathe",
        "location": "Production Hall A",
        "base": (68.0, 2.8, 14.0, 1750.0),
        "latest": (70.0, 3.0, 14.5, 1760.0),
    },
    {
        "machine_code": "PRS-002",
        "name": "Hydraulic Press",
        "machine_type": "Hydraulic Press",
        "location": "Production Hall A",
        "base": (72.0, 3.1, 15.0, 1800.0),
        "latest": (74.0, 3.2, 15.2, 1810.0),
    },
    {
        "machine_code": "CON-003",
        "name": "Conveyor Drive Motor",
        "machine_type": "Conveyor Motor",
        "location": "Assembly Line B",
        "base": (65.0, 2.5, 13.0, 1700.0),
        "latest": (67.0, 2.7, 13.5, 1720.0),
    },
    {
        "machine_code": "CMP-004",
        "name": "Industrial Air Compressor",
        "machine_type": "Air Compressor",
        "location": "Utility Room",
        "base": (74.0, 3.5, 15.0, 1750.0),
        "latest": (86.0, 6.1, 16.0, 1750.0),
    },
    {
        "machine_code": "ROB-005",
        "name": "Robotic Assembly Arm",
        "machine_type": "Industrial Robot",
        "location": "Assembly Line C",
        "base": (76.0, 3.8, 16.0, 1780.0),
        "latest": (94.0, 8.2, 22.0, 1780.0),
    },
]


def create_reading(base, index, latest):
    temperature, vibration, power, rpm = base

    # Deterministic variation for historical telemetry.
    variation = (index % 5) - 2

    values = (
        temperature + variation * 0.4,
        vibration + variation * 0.08,
        power + variation * 0.2,
        rpm + variation * 3,
    )

    if index == 14:
        return latest

    return values


def seed_database():
    init_db()
    db = SessionLocal()

    try:
        existing_count = db.query(Machine).count()

        if existing_count > 0:
            print(
                f"SEED CANCELLED: Database already contains "
                f"{existing_count} machine(s)."
            )
            print("No existing records were changed.")
            return

        now = datetime.utcnow()
        created_machines = []

        for config in MACHINE_CONFIG:
            machine = Machine(
                machine_code=config["machine_code"],
                name=config["name"],
                machine_type=config["machine_type"],
                location=config["location"],
                is_active=True,
                status="offline",
                health_score=100.0,
            )

            db.add(machine)
            db.flush()

            latest_telemetry = None

            for index in range(15):
                values = create_reading(
                    config["base"],
                    index,
                    config["latest"],
                )

                temperature, vibration, power, rpm = values

                telemetry = Telemetry(
                    machine_id=machine.id,
                    temperature=temperature,
                    vibration=vibration,
                    power_consumption=power,
                    rpm=rpm,
                    recorded_at=(
                        now - timedelta(minutes=14 - index)
                    ),
                )

                db.add(telemetry)
                latest_telemetry = telemetry

            # Update machine snapshot using its latest reading.
            health = evaluate_machine_health(
                temperature=config["latest"][0],
                vibration=config["latest"][1],
                power_consumption=config["latest"][2],
                rpm=config["latest"][3],
            )

            machine.temperature = config["latest"][0]
            machine.vibration = config["latest"][1]
            machine.power_consumption = config["latest"][2]
            machine.rpm = config["latest"][3]
            machine.health_score = health.health_score
            machine.status = health.status
            machine.updated_at = now

            created_machines.append(
                (machine, latest_telemetry, health)
            )

        # Persist all machines and telemetry before incident creation.
        db.commit()

        # Create incidents through the existing business logic.
        for machine, telemetry, health in created_machines:
            if health.status in {"warning", "critical"}:
                create_or_update_incident(
                    db=db,
                    machine=machine,
                    telemetry=telemetry,
                )

        machine_count = db.query(Machine).count()
        telemetry_count = db.query(Telemetry).count()
        incident_count = db.query(Incident).count()

        print("\nFORGETWIN DEMO DATA CREATED")
        print("--------------------------------")
        print(f"Machines:  {machine_count}")
        print(f"Telemetry: {telemetry_count}")
        print(f"Incidents: {incident_count}")

        print("\nMachine health:")
        for machine, _, health in created_machines:
            print(
                f"{machine.machine_code} | "
                f"{machine.name} | "
                f"{health.status} | "
                f"Health: {health.health_score}"
            )

        print("\nDATABASE SEED COMPLETED SUCCESSFULLY.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
