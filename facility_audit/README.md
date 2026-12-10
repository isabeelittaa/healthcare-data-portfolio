# Weekly facility reporting audit

How many facilities submitted their weekly visit totals, and did the reports arrive on time? This Python demo uses fictional facilities and synthetic aggregate visit counts. The two input CSVs are in `data/`.

From the repository root, run:

```bash
python3 facility_audit/audit.py --output-dir build/facility-audit
```

The audit expects one report from each active facility for each of the four weeks ending January 5–26, 2025. A report counts as on time if it arrives by the Monday after the week ends, inclusive. If multiple valid reports exist for the same facility and week, the earliest counts. Reports with the same submission date are resolved by CSV row order. An explicit zero visit count is a valid report.

- `facility_weeks.csv` lists each expected facility-week and its `on_time`, `late`, or `missing` status.
- `summary.json` counts the outcomes and lists issues by reason and source row. The CSV header is row 1. Coverage is received reports divided by expected reports.

The example has 12 expected reports, 9 received (7 on time and 2 late), and 3 missing. Six input rows are flagged, including one duplicate that would otherwise inflate coverage.
