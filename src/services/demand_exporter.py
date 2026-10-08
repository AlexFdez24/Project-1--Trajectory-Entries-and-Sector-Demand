from __future__ import annotations

import csv
from collections.abc import Iterable
from pathlib import Path

from src.models.demand import Demand

_HEADERS = [
    "Sector",
    "WindowStart",
    "WindowEnd",
    "Demand",
    "Capacity",
    "Overload",
]

_DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def _format_capacity(capacity: float | None) -> str:
    if capacity is None:
        return ""
    return f"{capacity:.2f}".rstrip("0").rstrip(".")


def export_demand_csv(
    demands: Iterable[Demand],
    path: str | Path,
    *,
    delimiter: str = ";",
    sort: bool = True,
    only_overloads: bool = False,
) -> Path:
    """Write *demands* to a CSV file at *path*.

    Parameters
    ----------
    sort : bool
        If True (default) rows are sorted by (sector, window start).
    only_overloads : bool
        If True only the windows with demand > capacity are written.
    """
    path = Path(path)

    rows = [d for d in demands if d.overloaded] if only_overloads else list(demands)

    if sort:
        rows.sort(key=lambda d: (d.sector_name, d.window_start))

    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, delimiter=delimiter)
        writer.writerow(_HEADERS)

        for d in rows:
            writer.writerow(
                [
                    d.sector_name,
                    d.window_start.strftime(_DATETIME_FORMAT),
                    d.window_end.strftime(_DATETIME_FORMAT),
                    d.demand,
                    _format_capacity(d.capacity),
                    "YES" if d.overloaded else "NO",
                ]
            )

    return path
