"""Render the SQLite CSV reports as a self-contained offline dashboard."""

import argparse
import csv
from dataclasses import dataclass
from datetime import date
from html import escape
from pathlib import Path
from string import Template
from typing import Iterable


@dataclass(frozen=True)
class Counts:
    appointments: int = 0
    eligible: int = 0
    no_shows: int = 0
    cancelled: int = 0

    @classmethod
    def from_csv(cls, row: dict[str, str]) -> "Counts":
        return cls(
            appointments=int(row["appointments"]),
            eligible=int(row["eligible_appointments"]),
            no_shows=int(row["no_show"]),
            cancelled=int(row["cancelled"]),
        )

    def rate_display(self) -> str:
        return f"{self.no_shows / self.eligible:.1%}" if self.eligible else "—"


def total_counts(counts: Iterable[Counts]) -> Counts:
    rows = list(counts)
    return Counts(
        appointments=sum(row.appointments for row in rows),
        eligible=sum(row.eligible for row in rows),
        no_shows=sum(row.no_shows for row in rows),
        cancelled=sum(row.cancelled for row in rows),
    )


def read_report(path: Path, *group_columns: str) -> list[dict[str, str]]:
    fields = {*group_columns, "appointments", "eligible_appointments", "no_show", "cancelled"}
    with path.open(encoding="utf-8", newline="") as report:
        reader = csv.DictReader(report)
        missing = fields.difference(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path.name} is missing columns: {', '.join(sorted(missing))}")
        return list(reader)


def count_table(rows: list[tuple[str, Counts]], group_heading: str) -> str:
    if not rows:
        return '<p class="empty-state">No appointments in this report.</p>'

    max_appointments = max(count.appointments for _, count in rows) or 1
    table_rows = []
    for label, count in rows:
        bar_width = count.appointments / max_appointments * 100
        table_rows.append(
            f"""<tr>
                <th scope="row">{escape(label)}</th>
                <td><div class="volume"><span class="bar" aria-hidden="true"><i style="width:{bar_width:.2f}%"></i></span><span>{count.appointments:,}</span></div></td>
                <td class="rate">{count.rate_display()}</td>
                <td>{count.no_shows:,}</td><td>{count.eligible:,}</td><td>{count.cancelled:,}</td>
            </tr>"""
        )
    return f"""<div class="table-scroll" tabindex="0" role="region" aria-label="{escape(group_heading)} appointment counts">
      <table><thead><tr><th scope="col">{escape(group_heading)}</th><th scope="col">Appointments</th>
        <th scope="col">No-show rate</th><th scope="col">No-shows</th><th scope="col">Eligible</th>
        <th scope="col">Cancelled</th></tr></thead><tbody>{''.join(table_rows)}</tbody></table>
    </div>"""


def month_label(value: str) -> str:
    return date.fromisoformat(f"{value}-01").strftime("%b %Y")


def clinic_tables(rows: list[dict[str, str]]) -> tuple[str, str, Counts]:
    by_clinic: dict[str, list[tuple[str, Counts]]] = {}
    by_month: dict[str, list[Counts]] = {}
    for row in sorted(rows, key=lambda record: record["month"]):
        counts = Counts.from_csv(row)
        month = month_label(row["month"])
        by_clinic.setdefault(row["clinic"], []).append((month, counts))
        by_month.setdefault(month, []).append(counts)

    combined = [(month, total_counts(counts)) for month, counts in by_month.items()]
    views = [("All clinics", combined)]
    views.extend(sorted(by_clinic.items()))
    options = []
    sections = []
    for index, (clinic, month_rows) in enumerate(views):
        options.append(f'<option value="clinic-{index}">{escape(clinic)}</option>')
        hidden = " hidden" if index else ""
        sections.append(
            f'<section id="clinic-{index}" class="clinic-view" aria-label="{escape(clinic)}"{hidden}>'
            f'{count_table(month_rows, "Month")}</section>'
        )
    return "\n".join(options), "\n".join(sections), total_counts(count for _, count in combined)


def build_dashboard(reports_dir: Path, output: Path) -> None:
    monthly = read_report(reports_dir / "clinic_monthly.csv", "month", "clinic")
    lead_time = read_report(reports_dir / "lead_time.csv", "lead_time_bucket")
    specialties = read_report(reports_dir / "specialty.csv", "specialty")
    clinic_options, clinic_views, totals = clinic_tables(monthly)

    template = Template(Path(__file__).with_name("template.html").read_text(encoding="utf-8"))
    page = template.substitute(
        appointment_count=f"{totals.appointments:,}",
        eligible_count=f"{totals.eligible:,}",
        no_show_count=f"{totals.no_shows:,}",
        cancelled_count=f"{totals.cancelled:,}",
        no_show_rate=totals.rate_display(),
        clinic_options=clinic_options,
        clinic_views=clinic_views,
        lead_time_table=count_table(
            [(row["lead_time_bucket"], Counts.from_csv(row)) for row in lead_time], "Lead time"
        ),
        specialty_table=count_table(
            [(row["specialty"], Counts.from_csv(row)) for row in specialties], "Specialty"
        ),
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(page, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports-dir", type=Path, default=Path("build/reports"))
    parser.add_argument("--output", type=Path, default=Path("build/dashboard.html"))
    args = parser.parse_args()
    try:
        build_dashboard(args.reports_dir, args.output)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Dashboard written to {args.output}")


if __name__ == "__main__":
    main()
