"""
Export trajectory entry results to CSV.

The project requires an entry results file with at least:
  Trajectory | Sector name | Entry time | Exit time | Duration

This module writes that CSV from a list[Entry].
"""

from __future__ import annotations

import csv
from pathlib import Path

from src.models.entry import Entry


_HEADERS = [
    "Trajectory",
    "Sector",
    "Entry",
    "Exit",
    "Duration_s",
]


def _format_time(dt) -> str:
    """Format a datetime as HH:MM:SS."""
    return dt.strftime("%H:%M:%S")


def export_entries_csv(
    entries: list[Entry],
    path: str | Path,
    *,
    delimiter: str = ";",
    sort: bool = True,
    include_date: bool = False,
) -> Path:
    """Write *entries* to a CSV file at *path*."""
    path = Path(path)

    if sort:
        entries = sorted(
            entries,
            key=lambda e: (e.entry_time, e.flight_identifier, e.sector_name),
        )

    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, delimiter=delimiter)
        headers = (
            ["Trajectory", "Date", "Sector", "Entry", "Exit", "Duration_s"]
            if include_date else _HEADERS
        )
        writer.writerow(headers)

        for entry in entries:
            row = [
                entry.flight_identifier,
                entry.sector_name,
                _format_time(entry.entry_time),
                _format_time(entry.exit_time),
                f"{entry.duration_seconds:.0f}",
            ]
            if include_date:
                row.insert(1, entry.entry_time.strftime("%Y-%m-%d"))
            writer.writerow(row)

    return path