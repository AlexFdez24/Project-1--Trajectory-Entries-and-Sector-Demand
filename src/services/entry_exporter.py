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


# Column headers matching the project specification
_HEADERS = [
    "Trajectory",
    "CallSign",
    "Sector",
    "Entry",
    "Exit",
    "Duration_s",
]


def _format_time(dt) -> str:
    """Format a datetime as HH:MM:SS (or HH:MM:SS.f if sub-second)."""
    if dt.microsecond:
        return dt.strftime("%H:%M:%S.") + f"{dt.microsecond // 1000:03d}"
    return dt.strftime("%H:%M:%S")


def export_entries_csv(
    entries: list[Entry],
    path: str | Path,
    *,
    delimiter: str = ";",
    sort: bool = True,
) -> Path:
    """Write *entries* to a CSV file at *path*.

    Parameters
    ----------
    entries : list[Entry]
        The detected trajectory entries.
    path : str | Path
        Destination file path.
    delimiter : str
        CSV column separator (default ``";"``, consistent with SO6/capacity files).
    sort : bool
        If True (default), rows are sorted by (entry_time, flight_identifier, sector).

    Returns
    -------
    Path
        The written file path.
    """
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
                    entry.call_sign,
                    entry.sector_name,
                    _format_time(entry.entry_time),
                    _format_time(entry.exit_time),
                    f"{entry.duration_seconds:.1f}",
                ]
            )

    return path
