# Healthcare Data Portfolio

Two AI-assisted portfolio projects that use synthetic data and run offline with Python 3.9 or later.

| Project | What it demonstrates |
| --- | --- |
| [Clinic Appointment Analytics](#clinic-appointment-analytics) | Clean appointment records, query SQLite, and explain no-show rates in a dashboard. |
| [Weekly Facility Reporting Audit](facility_audit/) | Reconcile expected facility reports against submissions and flag gaps in coverage and timeliness. |

## Clinic Appointment Analytics

The workflow uses fictional appointment records with no patient identifiers.

| Component | What it does |
| --- | --- |
| [Python data pipeline](src/clinic_pipeline.py) | Generates repeatable CSV input, normalizes categories, validates dates, and loads one row per appointment into SQLite. It logs rejected rows and their reasons. |
| [SQLite reports](sql/) | Groups appointment counts and no-show rates by clinic and month, booking lead time, and specialty. It exports each report to CSV. |
| [Offline dashboard](dashboard/) | Turns the CSVs into a standalone HTML dashboard with a clinic filter. [Download the example HTML](demo/dashboard.html) using GitHub's download button and open it in a browser. |

### Run it locally

Run these commands from the repository root. No packages need to be installed.

```sh
python3 src/clinic_pipeline.py --output-dir build
python3 sql/run_reports.py --database build/clinic.db --output-dir build/reports
python3 dashboard/build_dashboard.py --reports-dir build/reports --output build/dashboard.html
python3 -m unittest discover -s tests -v
```

Open `build/dashboard.html` in a browser. Look in `build/quality_report.json` for the row counts and rejection reasons or in `build/appointments_rejected.csv` for source row numbers and original values.

### What the demo reports

The default seed produces 2,437 source rows. The pipeline loads 2,196 appointments and records 241 rejects, including 37 duplicate IDs. The first valid row for an appointment ID is kept.

| Result | Count |
| --- | ---: |
| Attended | 1,722 |
| No-show | 293 |
| Cancelled | 181 |
| Total appointments | 2,196 |
| No-show rate | 14.54% |

The no-show rate is **no-shows ÷ (attended + no-shows)**, so 293 ÷ 2,015 = 14.54%. Cancelled appointments still count toward total volume. A group with zero attended appointments and zero no-shows has no defined rate. Booking lead time is the number of days from booking to the scheduled appointment date.

Start with the clinic filter and compare one month's count and rate to the corresponding row in `clinic_monthly.csv`. Then compare the four lead-time groups in `lead_time.csv`. The generator assigns a higher no-show probability to longer lead times, so the pattern illustrates how the reports work and reflects the simulation assumptions.

### Data fields

| Field | Meaning |
| --- | --- |
| `appointment_id` | Synthetic appointment identifier and SQLite primary key |
| `clinic` | One of three fictional locations |
| `specialty` | General Practice, Dental, or Physical Therapy |
| `booked_on` | Booking date in YYYY-MM-DD format |
| `appointment_on` | Scheduled date in YYYY-MM-DD format |
| `status` | `attended`, `no_show`, or `cancelled` |

Validation checks the appointment ID format, recognized categories, calendar dates, and appointment dates on or after booking. The database adds constraints for the primary key, appointment date ordering, and status.
