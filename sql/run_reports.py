"""Run the SQLite appointment queries and export each result as CSV."""

import argparse
import csv
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory


REPORTS = ("clinic_monthly", "lead_time", "specialty")
SQL_DIR = Path(__file__).resolve().parent


def export_reports(database: Path, output_dir: Path) -> list[Path]:
    """Read a single database snapshot and write the three reports."""
    if not database.is_file():
        raise FileNotFoundError(f"Database file does not exist: {database}")

    database_uri = f"{database.resolve().as_uri()}?mode=ro"
    output_dir.mkdir(parents=True, exist_ok=True)
    report_paths = [output_dir / f"{name}.csv" for name in REPORTS]

    with TemporaryDirectory(prefix=".reports-", dir=output_dir) as staging_dir:
        with closing(sqlite3.connect(database_uri, uri=True)) as connection:
            connection.execute("BEGIN")
            for name, destination in zip(REPORTS, report_paths):
                query = (SQL_DIR / f"{name}.sql").read_text(encoding="utf-8")
                result = connection.execute(query)
                temporary_csv = Path(staging_dir) / destination.name
                with temporary_csv.open("w", encoding="utf-8", newline="") as report_file:
                    writer = csv.writer(report_file)
                    writer.writerow(column[0] for column in result.description)
                    writer.writerows(result)

        for destination in report_paths:
            (Path(staging_dir) / destination.name).replace(destination)

    return report_paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("build/clinic.db"))
    parser.add_argument("--output-dir", type=Path, default=Path("build/reports"))
    args = parser.parse_args()

    try:
        paths = export_reports(args.database, args.output_dir)
    except (OSError, sqlite3.Error) as error:
        parser.exit(1, f"Could not export reports: {error}\n")

    for path in paths:
        print(f"Saved {path}")


if __name__ == "__main__":
    main()
