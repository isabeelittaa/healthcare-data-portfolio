import csv
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from sql.run_reports import export_reports


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as report:
        return list(csv.DictReader(report))


class ReportTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.database = Path(workspace.name) / "clinic test.db"
        self.output_dir = Path(workspace.name) / "reports"
        self.connection = sqlite3.connect(self.database)
        self.addCleanup(self.connection.close)
        self.connection.execute("""
            CREATE TABLE appointments (
                appointment_id TEXT PRIMARY KEY,
                clinic TEXT NOT NULL,
                specialty TEXT NOT NULL,
                booked_on TEXT NOT NULL,
                appointment_on TEXT NOT NULL,
                status TEXT NOT NULL
            )
        """)

    def test_rate_excludes_cancellations_and_lead_time_boundaries_count_once(self):
        visit = date(2025, 1, 10)
        scenarios = [
            (0, "attended"), (3, "no_show"), (4, "cancelled"),
            (7, "attended"), (8, "no_show"), (14, "attended"), (15, "cancelled"),
        ]
        records = [
            (str(i), "Central", "Primary care", (visit - timedelta(days=days)).isoformat(),
             visit.isoformat(), status)
            for i, (days, status) in enumerate(scenarios)
        ]
        records.append(("7", "West", "Dermatology", "2025-02-01", "2025-02-02", "cancelled"))
        self.connection.executemany("INSERT INTO appointments VALUES (?, ?, ?, ?, ?, ?)", records)
        self.connection.commit()

        monthly, lead_time, specialty = map(read_rows, export_reports(self.database, self.output_dir))

        self.assertEqual(monthly[0], {
            "month": "2025-01", "clinic": "Central", "appointments": "7", "attended": "3",
            "no_show": "2", "cancelled": "2", "eligible_appointments": "5", "no_show_rate_pct": "40.0",
        })
        self.assertEqual(monthly[1]["month"], "2025-02")
        self.assertEqual(monthly[1]["eligible_appointments"], "0")
        self.assertEqual(monthly[1]["no_show_rate_pct"], "")
        self.assertEqual([
            (row["lead_time_bucket"], row["appointments"], row["no_show_rate_pct"])
            for row in lead_time
        ], [
            ("0-3 days", "3", "50.0"), ("4-7 days", "2", "0.0"),
            ("8-14 days", "2", "50.0"), ("15+ days", "1", ""),
        ])
        self.assertEqual([
            (row["specialty"], row["no_show_rate_pct"]) for row in specialty
        ], [("Dermatology", ""), ("Primary care", "40.0")])

    def test_empty_source_keeps_csv_headers_and_zero_count_lead_time_buckets(self):
        self.connection.commit()

        monthly, lead_time, specialty = export_reports(self.database, self.output_dir)

        self.assertTrue(monthly.read_text(encoding="utf-8").startswith("month,clinic,"))
        self.assertTrue(specialty.read_text(encoding="utf-8").startswith("specialty,"))
        self.assertEqual(read_rows(monthly), [])
        self.assertEqual(read_rows(specialty), [])
        rows = read_rows(lead_time)
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(row["appointments"] == "0" and row["no_show_rate_pct"] == "" for row in rows))

    def test_missing_database_is_rejected_without_creating_a_file(self):
        missing = self.database.with_name("missing.db")
        with self.assertRaises(FileNotFoundError):
            export_reports(missing, self.output_dir)
        self.assertFalse(missing.exists())


if __name__ == "__main__":
    unittest.main()
