import csv
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from src.clinic_pipeline import clean_appointments, run_pipeline


class ClinicPipelineTests(unittest.TestCase):
    def test_normalizes_and_keeps_first_valid_occurrence(self):
        raw = {
            "appointment_id": " apt-000001 ",
            "clinic": " central ",
            "specialty": "GENERAL PRACTICE",
            "booked_on": "2025-01-02",
            "appointment_on": "2025-01-02",
            "status": " NO-SHOW ",
        }
        earlier_invalid = {**raw, "appointment_on": "2025-01-01"}
        later_duplicate = {**raw, "status": "attended"}
        accepted, rejected = clean_appointments([earlier_invalid, raw, later_duplicate])

        self.assertEqual(accepted, [{
            "appointment_id": "APT-000001",
            "clinic": "Central",
            "specialty": "General Practice",
            "booked_on": "2025-01-02",
            "appointment_on": "2025-01-02",
            "status": "no_show",
        }])
        self.assertEqual(
            [(row["source_row"], row["reason"]) for row in rejected],
            [(2, "appointment_before_booking"), (4, "duplicate_appointment_id")],
        )

    def test_rejects_invalid_categories_and_dates(self):
        valid = {
            "appointment_id": "APT-000001",
            "clinic": "Central",
            "specialty": "General Practice",
            "booked_on": "2025-01-02",
            "appointment_on": "2025-01-03",
            "status": "attended",
        }
        variants = (
            ("appointment_id", "", "invalid_appointment_id"),
            ("clinic", "Closed Site", "unknown_clinic"),
            ("specialty", "Unknown", "unknown_specialty"),
            ("status", "unknown", "unknown_status"),
            ("appointment_on", "2025-02-30", "invalid_date"),
            ("appointment_on", "20250103", "invalid_date"),
        )
        accepted, rejected = clean_appointments([
            {**valid, field: value} for field, value, _ in variants
        ])
        self.assertEqual(accepted, [])
        self.assertEqual([row["reason"] for row in rejected], [reason for _, _, reason in variants])

    def test_pipeline_reconciles_all_rows_and_can_be_rerun(self):
        with TemporaryDirectory() as folder:
            output_dir = Path(folder)
            run_pipeline(output_dir)
            report_path = output_dir / "quality_report.json"
            report = json.loads(report_path.read_text(encoding="utf-8"))
            table_sizes = {}
            for kind in ("raw", "clean", "rejected"):
                with (output_dir / f"appointments_{kind}.csv").open(encoding="utf-8", newline="") as f:
                    table_sizes[kind] = sum(1 for _ in csv.DictReader(f))

            self.assertEqual(report["raw_rows"], table_sizes["raw"])
            self.assertEqual(report["accepted_rows"], table_sizes["clean"])
            self.assertEqual(report["rejected_rows"], table_sizes["rejected"])
            self.assertEqual(report["raw_rows"], report["accepted_rows"] + report["rejected_rows"])
            self.assertEqual(report["rejected_rows"], sum(report["rejections_by_reason"].values()))
            self.assertGreater(report["rejections_by_reason"]["duplicate_appointment_id"], 0)

            with closing(sqlite3.connect(output_dir / "clinic.db")) as database:
                counts = database.execute(
                    "SELECT COUNT(*), COUNT(DISTINCT appointment_id) FROM appointments"
                ).fetchone()
                self.assertEqual(counts, (report["accepted_rows"], report["accepted_rows"]))

            first_run = {path.name: path.read_bytes() for path in output_dir.iterdir()}
            run_pipeline(output_dir)
            self.assertEqual(first_run, {path.name: path.read_bytes() for path in output_dir.iterdir()})


if __name__ == "__main__":
    unittest.main()
