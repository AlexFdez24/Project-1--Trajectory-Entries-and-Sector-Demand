from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path

from src.models.demand import Demand
from src.models.sectors import Airspace
from src.services.demand_calculator import EntryWindowIndex, scaled_capacity

_HEADERS = [
    "Sector",
    "WindowStart",
    "WindowEnd",
    "Demand",
    "Capacity",
    "Overload",
]

_DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"

# Optional format used by the Overview -> Export results tab. The legacy
# demand CSV remains unchanged when overview_columns is False.
_OVERVIEW_HEADERS = [
    "Sector", "WindowStart", "WindowEnd", "Entries",
    "Capacity", "UsagePercent", "Overloaded",
]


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
    overview_columns: bool = False,
) -> Path:
    """Write *demands* to a CSV file at *path*.

    Parameters
    ----------
    sort : bool
        If True (default) rows are sorted by (sector, window start).
    only_overloads : bool
        If True only the windows with demand > capacity are written.
    overview_columns : bool
        When True use the same labels and percentage units as Overview:
        Entries, UsagePercent and Overloaded. Missing or zero capacity has
        no meaningful percentage and is left blank. Default False retains
        the original CSV format for existing users.
    """
    path = Path(path)

    rows = [d for d in demands if d.overloaded] if only_overloads else list(demands)

    if sort:
        rows.sort(key=lambda d: (d.sector_name, d.window_start))

    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, delimiter=delimiter)
        writer.writerow(_OVERVIEW_HEADERS if overview_columns else _HEADERS)

        for d in rows:
            common = [
                d.sector_name,
                d.window_start.strftime(_DATETIME_FORMAT),
                d.window_end.strftime(_DATETIME_FORMAT),
                d.demand,
                _format_capacity(d.capacity),
            ]
            if overview_columns:
                # Overview reports utilization only when a meaningful positive
                # capacity is declared; an unknown/zero capacity is not "NO".
                if d.capacity is None or d.capacity <= 0:
                    writer.writerow([*common, "", ""])
                else:
                    usage = 100.0 * d.demand / d.capacity
                    percentage = f"{usage:.1f}".rstrip("0").rstrip(".")
                    writer.writerow([*common, percentage, "YES" if usage > 100 else "NO"])
            else:
                writer.writerow([*common, "YES" if d.overloaded else "NO"])

    return path


# ---------------------------------------------------------------------------
# Overview demand exports: sector selection + time sampling + CSV writer
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class OverviewDemandRow:
    sector: str
    start: datetime
    end: datetime
    entries: int
    capacity: float | None

    @property
    def utilization_percent(self) -> float | None:
        if self.capacity is None or self.capacity <= 0:
            return None
        return 100.0 * self.entries / self.capacity

    @property
    def overloaded(self) -> bool | None:
        if self.utilization_percent is None:
            return None
        return self.utilization_percent > 100.0


def daily_sample_times(day: date, step_minutes: int) -> list[datetime]:
    """All window *starts* within the selected calendar day."""
    if step_minutes <= 0:
        raise ValueError("Step must be greater than zero")
    midnight = datetime.combine(day, time.min)
    return [midnight + timedelta(minutes=minute)
            for minute in range(0, 24 * 60, step_minutes)]


def collect_overview_demand_rows(
    airspace: Airspace,
    entry_index: EntryWindowIndex,
    capacity_by_sector: Mapping[str, float],
    sample_times: Iterable[datetime],
    window_minutes: int,
    *,
    centre: str | None,
    flight_level: int,
) -> list[OverviewDemandRow]:
    """Reproduce Overview's per-window sector counts with its exact filters.

    Includes zero-entry sectors and sectors with no declared capacity, since
    they still have rows in Overview. A sector is included if it is active at
    the window's start and any of its volumes contains the selected FL.
    """
    if window_minutes <= 0:
        raise ValueError("Window must be greater than zero")

    delta = timedelta(minutes=window_minutes)
    visible_at_level: dict[str, bool] = {}
    result: list[OverviewDemandRow] = []

    # Cache level visibility to avoid reconstructing operational polygons for
    # every five-minute window; operational sector geometry is time-invariant.
    def is_visible(name: str) -> bool:
        if name not in visible_at_level:
            sector = airspace.operational_sector(name)
            visible_at_level[name] = bool(sector is not None and any(
                volume.contains_level(flight_level)
                for volume in sector.volumes
            ))
        return visible_at_level[name]

    for start in sample_times:
        end = start + delta
        active_names: set[str] = set()
        for period in airspace.opening_periods:
            if centre is not None and period.acc_name != centre:
                continue
            if not period.contains(start):
                continue
            config = airspace.configurations.get(
                (period.acc_name, period.configuration_name)
            )
            if config is not None:
                active_names.update(config.sector_names)

        for name in sorted(n for n in active_names if is_visible(n)):
            hourly = capacity_by_sector.get(name)
            capacity = (
                scaled_capacity(hourly, window_minutes)
                if hourly is not None else None
            )
            result.append(OverviewDemandRow(
                sector=name,
                start=start,
                end=end,
                entries=entry_index.count(name, start, end),
                capacity=capacity,
            ))
    return result



def export_overview_demand_csv(
    rows: Iterable[OverviewDemandRow], path: str | Path,
    *, delimiter: str = ";",
) -> Path:
    """Export a snapshot or daily Overview demand in the same CSV writer."""
    demands = (
        Demand(
            sector_name=row.sector,
            window_start=row.start,
            window_end=row.end,
            demand=row.entries,
            capacity=row.capacity,
        )
        for row in rows
    )
    return export_demand_csv(
        demands, path, delimiter=delimiter,
        sort=False, overview_columns=True,
    )
