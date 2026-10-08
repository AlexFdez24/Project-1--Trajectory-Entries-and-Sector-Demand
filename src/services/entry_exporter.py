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
        writer.writerow(_HEADERS)

        for entry in entries:
            writer.writerow(
                [
                    entry.flight_identifier,
                    entry.sector_name,
                    _format_time(entry.entry_time),
                    _format_time(entry.exit_time),
                    f"{entry.duration_seconds:.0f}",
                ]
            )

    return path