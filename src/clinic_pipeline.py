"""Generate synthetic appointment records, check their quality, and load SQLite."""

import argparse
from collections import Counter
from contextlib import closing
import csv
from datetime import date, timedelta
import json
from pathlib import Path
import random
import re
import sqlite3
from tempfile import TemporaryDirectory


SEED = 2025
APPOINTMENT_COUNT = 2400
FIELDS = ("appointment_id", "clinic", "specialty", "booked_on", "appointment_on", "status")
CLINICS = ("Central", "North", "South")
SPECIALTIES = ("General Practice", "Dental", "Physical Therapy")
STATUSES = ("attended", "no_show", "cancelled")
MONTHLY_WEIGHTS = (1.2, 1.2, 1.1, 1.0, 1.0, 0.9, 0.8, 0.8, 1.0, 1.1, 1.2, 0.9)


def generate_appointments():
    rng = random.Random(SEED)
    first_day = date(2025, 1, 1)
    days = [first_day + timedelta(days=offset) for offset in range(365)]
    workdays = [day for day in days if day.weekday() < 5]
    weights = [MONTHLY_WEIGHTS[day.month - 1] for day in workdays]
    appointment_days = rng.choices(workdays, weights=weights, k=APPOINTMENT_COUNT)

    rows = []
    for number, appointment_day in enumerate(appointment_days, start=1):
        clinic = rng.choices(CLINICS, weights=(5, 3, 2))[0]
        specialty = rng.choices(SPECIALTIES, weights=(5, 3, 2))[0]
        min_lead, max_lead = rng.choices(((0, 7), (8, 21), (22, 45)), weights=(5, 3, 2))[0]
        lead_time = rng.randint(min_lead, max_lead)
        # These probabilities are design inputs for the simulation.
        no_show_probability = 0.08 + 0.004 * lead_time
        cancellation_probability = 0.08 if appointment_day.month < 11 else 0.12
        status_weights = (
            1 - no_show_probability - cancellation_probability,
            no_show_probability,
            cancellation_probability,
        )
        status = rng.choices(STATUSES, weights=status_weights)[0]
        appointment = {
            "appointment_id": f"APT-{number:06d}",
            "clinic": clinic,
            "specialty": specialty,
            "booked_on": (appointment_day - timedelta(days=lead_time)).isoformat(),
            "appointment_on": appointment_day.isoformat(),
            "status": status,
        }
        # Inject data entry errors, then duplicate some otherwise clean records.
        raw_appointment = appointment.copy()
        if number % 71 == 0:
            raw_appointment["appointment_id"] = ""
        elif number % 67 == 0:
            raw_appointment["appointment_on"] = "2025-02-30"
        elif number % 59 == 0:
            raw_appointment["status"] = "unknown"
        elif number % 53 == 0:
            raw_appointment["booked_on"] = (appointment_day + timedelta(days=1)).isoformat()
        elif number % 47 == 0:
            raw_appointment["clinic"] = "Closed Site"
        elif number % 19 == 0:
            raw_appointment["clinic"] = f" {clinic.lower()} "
            raw_appointment["status"] = f" {status.upper().replace('_', '-')} "
        rows.append(raw_appointment)

        if number % 61 == 0 and raw_appointment == appointment:
            rows.append(raw_appointment.copy())
    return rows


def normalize_appointment(raw):
    """Return a normalized row and its first validation issue, if any."""
    row = {field: raw[field].strip() for field in FIELDS}
    row["appointment_id"] = row["appointment_id"].upper()
    row["clinic"] = row["clinic"].title()
    row["specialty"] = row["specialty"].title()
    row["status"] = "_".join(row["status"].lower().replace("-", " ").split())

    if not re.fullmatch(r"APT-[0-9]{6}", row["appointment_id"]):
        return row, "invalid_appointment_id"
    if row["clinic"] not in CLINICS:
        return row, "unknown_clinic"
    if row["specialty"] not in SPECIALTIES:
        return row, "unknown_specialty"
    if row["status"] not in STATUSES:
        return row, "unknown_status"

    try:
        booked = date.fromisoformat(row["booked_on"])
        appointment = date.fromisoformat(row["appointment_on"])
    except ValueError:
        return row, "invalid_date"
    if booked.isoformat() != row["booked_on"] or appointment.isoformat() != row["appointment_on"]:
        return row, "invalid_date"
    if appointment < booked:
        return row, "appointment_before_booking"
    return row, None


def clean_appointments(raw_rows):
    accepted = []
    rejected = []
    seen_ids = set()
    for source_row, raw in enumerate(raw_rows, start=2):
        row, issue = normalize_appointment(raw)
        if issue is None and row["appointment_id"] in seen_ids:
            issue = "duplicate_appointment_id"
        if issue is not None:
            rejected.append({"source_row": source_row, "reason": issue, **raw})
        else:
            seen_ids.add(row["appointment_id"])
            accepted.append(row)
    return accepted, rejected


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def load_sqlite(path, rows):
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("""
            CREATE TABLE appointments (
                appointment_id TEXT PRIMARY KEY NOT NULL,
                clinic TEXT NOT NULL,
                specialty TEXT NOT NULL,
                booked_on TEXT NOT NULL,
                appointment_on TEXT NOT NULL CHECK (appointment_on >= booked_on),
                status TEXT NOT NULL CHECK (status IN ('attended', 'no_show', 'cancelled'))
            )
        """)
        connection.executemany("""
            INSERT INTO appointments (appointment_id, clinic, specialty, booked_on, appointment_on, status)
            VALUES (:appointment_id, :clinic, :specialty, :booked_on, :appointment_on, :status)
        """, rows)


def run_pipeline(output_dir):
    output_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output_dir) as temporary_dir:
        staging = Path(temporary_dir)
        raw_path = staging / "appointments_raw.csv"
        write_csv(raw_path, FIELDS, generate_appointments())
        with raw_path.open(encoding="utf-8", newline="") as raw_file:
            accepted, rejected = clean_appointments(csv.DictReader(raw_file))

        write_csv(staging / "appointments_clean.csv", FIELDS, accepted)
        write_csv(staging / "appointments_rejected.csv", ("source_row", "reason", *FIELDS), rejected)
        load_sqlite(staging / "clinic.db", accepted)

        report = {
            "seed": SEED,
            "raw_rows": len(accepted) + len(rejected),
            "accepted_rows": len(accepted),
            "rejected_rows": len(rejected),
            "rejections_by_reason": dict(Counter(row["reason"] for row in rejected)),
        }
        (staging / "quality_report.json").write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        for output in staging.iterdir():
            output.replace(output_dir / output.name)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("build"))
    args = parser.parse_args()
    report = run_pipeline(args.output_dir)
    print(
        f"Loaded {report['accepted_rows']:,} appointments into {args.output_dir / 'clinic.db'}. "
        f"Rejected {report['rejected_rows']:,} source rows."
    )


if __name__ == "__main__":
    main()
