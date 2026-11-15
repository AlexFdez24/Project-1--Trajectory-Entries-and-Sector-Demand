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

_OVERVIEW_HEADERS = [
    "Sector", "WindowStart", "WindowEnd", "Entries",
    "Capacity", "UsagePercent", "Overloaded",
]

# ==============================================================================================
# Function: _format_capacity
# Description: Formats a sector capacity value for CSV output.
#
# Inputs:
#   capacity : float | None
#
# Outputs:
#   return : str
# ==============================================================================================
def _format_capacity(capacity: float | None) -> str:
    if capacity is None:
        return ""
    return f"{capacity:.2f}".rstrip("0").rstrip(".")

# ==============================================================================================
# Function: export_demand_csv
# Description: Write *demands* to a CSV file at *path*.
#
# Inputs:
#   demands : Iterable[Demand]
#   path : str | Path
#   delimiter : str = ';'
#   sort : bool = True
#   only_overloads : bool = False
#   overview_columns : bool = False
#
# Outputs:
#   return : Path
# ==============================================================================================
def export_demand_csv(
    demands: Iterable[Demand],
    path: str | Path,
    *,
    delimiter: str = ";",
    sort: bool = True,
    only_overloads: bool = False,
    overview_columns: bool = False,
) -> Path:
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
                if d.capacity is None or d.capacity <= 0:
                    writer.writerow([*common, "", ""])
                else:
                    usage = 100.0 * d.demand / d.capacity
                    percentage = f"{usage:.1f}".rstrip("0").rstrip(".")
                    writer.writerow([*common, percentage, "YES" if usage > 100 else "NO"])
            else:
                writer.writerow([*common, "YES" if d.overloaded else "NO"])

    return path

# ==============================================================================================
# Class: OverviewDemandRow
# Description: Stores one row of demand information displayed or exported by Overview.
#
# Attributes:
#   sector   : Name of the sector associated with the demand record [str].
#   start    : Start of the time window [datetime].
#   end      : End of the time window [datetime].
#   entries  : Number of aircraft entries during the time window [int].
#   capacity : Available or configured sector capacity [float | None].
# ==============================================================================================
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

# ==============================================================================================
# Function: daily_sample_times
# Description: All window *starts* within the selected calendar day.
#
# Inputs:
#   day : date
#   step_minutes : int
#
# Outputs:
#   return : list[datetime]
# ==============================================================================================
def daily_sample_times(day: date, step_minutes: int) -> list[datetime]:
    if step_minutes <= 0:
        raise ValueError("Step must be greater than zero")
    midnight = datetime.combine(day, time.min)
    return [midnight + timedelta(minutes=minute)
            for minute in range(0, 24 * 60, step_minutes)]

# =======================================================================================================
# Function: collect_overview_demand_rows
# Description: Reproduce Overview's per-window sector counts with its exact filters. Includes zero-entry
#              sectors and sectors with no declared capacity, since they still have rows in Overview. A
#              sector is included if it is active at the window's start and any of its volumes contains
#              the selected FL.
#
# Inputs:
#   airspace : Airspace
#   entry_index : EntryWindowIndex
#   capacity_by_sector : Mapping[str, float]
#   sample_times : Iterable[datetime]
#   window_minutes : int
#   centre : str | None
#   flight_level : int
#
# Outputs:
#   return : list[OverviewDemandRow]
# =======================================================================================================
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
    if window_minutes <= 0:
        raise ValueError("Window must be greater than zero")

    delta = timedelta(minutes=window_minutes)
    visible_at_level: dict[str, bool] = {}
    result: list[OverviewDemandRow] = []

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

# ==============================================================================================
# Function: export_overview_demand_csv
# Description: Export a snapshot or daily Overview demand in the same CSV writer.
#
# Inputs:
#   rows : Iterable[OverviewDemandRow]
#   path : str | Path
#   delimiter : str = ';'
#
# Outputs:
#   return : Path
# ==============================================================================================
def export_overview_demand_csv(
    rows: Iterable[OverviewDemandRow], path: str | Path,
    *, delimiter: str = ";",
) -> Path:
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