"""Audit four weeks of synthetic facility-level visit reporting."""

import argparse
from collections import Counter
import csv
from datetime import date, timedelta
import json
from pathlib import Path


DATA_DIR = Path(__file__).resolve().parent / "data"
FIRST_WEEK_END = date(2025, 1, 5)
WEEK_ENDINGS = tuple(FIRST_WEEK_END + timedelta(weeks=offset) for offset in range(4))
FIELDS = ("facility_id", "facility_name", "week_ending", "due_on", "submitted_on", "visit_count", "status")


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def validate_submission(row, facilities):
    facility = facilities.get(row["facility_id"])
    if facility is None:
        return None, "unknown_facility"
    if facility["active"] != "yes":
        return None, "inactive_facility"

    try:
        week_ending = date.fromisoformat(row["week_ending"])
        submitted_on = date.fromisoformat(row["submitted_on"])
    except (TypeError, ValueError):
        return None, "invalid_date"
    if week_ending.isoformat() != row["week_ending"] or submitted_on.isoformat() != row["submitted_on"]:
        return None, "invalid_date"
    if week_ending not in WEEK_ENDINGS:
        return None, "unexpected_week"
    if submitted_on < week_ending:
        return None, "submission_before_week_end"

    try:
        visit_count = int(row["visit_count"])
    except (TypeError, ValueError):
        return None, "invalid_visit_count"
    if visit_count < 0:
        return None, "invalid_visit_count"

    return (week_ending, submitted_on, visit_count), None


def audit(facilities, raw_submissions):
    submissions = {}
    flags = {}
    for source_row, row in enumerate(raw_submissions, start=2):
        values, issue = validate_submission(row, facilities)
        if issue:
            flags[source_row] = issue
            continue

        week_ending, submitted_on, visit_count = values
        key = (row["facility_id"], week_ending)
        previous = submissions.get(key)
        if previous is not None:
            previous_date, _, previous_row = previous
            if submitted_on >= previous_date:
                flags[source_row] = "duplicate_submission"
                continue
            flags[previous_row] = "duplicate_submission"
        submissions[key] = (submitted_on, visit_count, source_row)

    results = []
    for facility_id, facility in sorted(facilities.items()):
        if facility["active"] != "yes":
            continue
        for week_ending in WEEK_ENDINGS:
            due_on = week_ending + timedelta(days=1)
            submission = submissions.get((facility_id, week_ending))
            result = {
                "facility_id": facility_id,
                "facility_name": facility["facility_name"],
                "week_ending": week_ending.isoformat(),
                "due_on": due_on.isoformat(),
                "submitted_on": "",
                "visit_count": "",
                "status": "missing",
            }
            if submission is not None:
                submitted_on, visit_count, _ = submission
                result["submitted_on"] = submitted_on.isoformat()
                result["visit_count"] = visit_count
                result["status"] = "on_time" if submitted_on <= due_on else "late"
            results.append(result)

    counts = Counter(row["status"] for row in results)
    received = counts["on_time"] + counts["late"]
    summary = {
        "expected_reports": len(results),
        "received_reports": received,
        "on_time_reports": counts["on_time"],
        "late_reports": counts["late"],
        "missing_reports": counts["missing"],
        "coverage_pct": round(100 * received / len(results), 1) if results else None,
        "source_rows": len(raw_submissions),
        "flagged_rows_by_reason": dict(Counter(flags.values())),
        "flagged_rows": [{"source_row": row, "reason": flags[row]} for row in sorted(flags)],
    }
    return results, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("build/facility-audit"))
    args = parser.parse_args()

    facilities = {row["facility_id"]: row for row in read_csv(DATA_DIR / "facilities.csv")}
    results, summary = audit(facilities, read_csv(DATA_DIR / "submissions.csv"))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with (args.output_dir / "facility_weeks.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(results)
    (args.output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"Received {summary['received_reports']} of {summary['expected_reports']} expected reports. "
          f"Wrote the audit to {args.output_dir}.")


if __name__ == "__main__":
    main()
