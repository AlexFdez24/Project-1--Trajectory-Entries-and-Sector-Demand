from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta

from src.models.demand import Demand
from src.models.entry import Entry
from src.models.sectors import Airspace
from src.services.trajectory_entry_detector import _ActiveSectorSchedule

ActiveIntervals = Mapping[str, list[tuple[datetime, datetime]]]

CAPACITY_REFERENCE_MINUTES = 60

# ==============================================================================================
# Class: EntryWindowIndex
# Description: Indexes detected entries to answer GUI time-window queries efficiently.
#
# Attributes:
#   _all_times : Sorted timestamps of all indexed entries [list[datetime]].
#   _entries   : Entries grouped by sector name [dict[str, list[Entry]]].
#   _times     : Sorted entry timestamps grouped by sector name [dict[str, list[datetime]]].
# ==============================================================================================
class EntryWindowIndex:
    def __init__(self, entries: Iterable[Entry]) -> None:
        groups: dict[str, list[Entry]] = defaultdict(list)
        self._all_times: list[datetime] = []
        for entry in entries:
            groups[entry.sector_name].append(entry)
            self._all_times.append(entry.entry_time)
        self._all_times.sort()
        self._entries: dict[str, list[Entry]] = {}
        self._times: dict[str, list[datetime]] = {}
        for name, sector_entries in groups.items():
            sector_entries.sort(key=lambda e: (e.entry_time, e.flight_identifier))
            self._entries[name] = sector_entries
            self._times[name] = [e.entry_time for e in sector_entries]

    def count(self, sector: str, start: datetime, end: datetime) -> int:
        times = self._times.get(sector, ())
        return bisect_left(times, end) - bisect_left(times, start)

    def for_sector(self, sector: str, start: datetime, end: datetime) -> list[Entry]:
        times = self._times.get(sector, ())
        return self._entries.get(sector, [])[bisect_left(times, start):bisect_left(times, end)]

    def demand_for_window(
        self,
        sector: str,
        start: datetime,
        end: datetime,
        hourly_capacity: float,
    ) -> Demand:
        minutes = (end - start).total_seconds() / 60
        if minutes <= 0:
            raise ValueError("The time window must be greater than zero")
        return Demand(
            sector_name=sector,
            window_start=start,
            window_end=end,
            demand=self.count(sector, start, end),
            capacity=scaled_capacity(hourly_capacity, minutes),
        )

# =======================================================================================================
# Function: active_intervals_by_sector
# Description: Merged [start, end) intervals in which each sector is active. Built in one pass over the
#              opening scheme (same logic the entry detector uses). If *sector_names* is None every
#              sector referenced by a configuration is included.
#
# Inputs:
#   airspace : Airspace
#   sector_names : Iterable[str] | None = None
#
# Outputs:
#   return : dict[str, list[tuple[datetime, datetime]]]
# =======================================================================================================
def active_intervals_by_sector(
    airspace: Airspace,
    sector_names: Iterable[str] | None = None,
) -> dict[str, list[tuple[datetime, datetime]]]:
    if sector_names is None:
        names = {
            name
            for configuration in airspace.configurations.values()
            for name in configuration.sector_names
        }
    else:
        names = set(sector_names)

    return dict(_ActiveSectorSchedule(airspace, names).intervals)

# =======================================================================================================
# Function: scaled_capacity
# Description: Capacity applicable to one integration window. With "scale_to_window" the hourly
#              capacity is scaled proportionally (60 min -> unchanged, 20 min -> one third). Without it
#              the declared value is used as is for any window length.
#
# Inputs:
#   hourly_capacity : float
#   window_minutes : float
#   scale_to_window : bool = True
#
# Outputs:
#   return : float
# ======================================================================================================
def scaled_capacity(
    hourly_capacity: float,
    window_minutes: float,
    scale_to_window: bool = True,
) -> float:
    if not scale_to_window:
        return float(hourly_capacity)

    return hourly_capacity * window_minutes / CAPACITY_REFERENCE_MINUTES

# ==============================================================================================
# Function: sectors_without_capacity
# Description: Sectors that have entries but no valid capacity (they are omitted).
#
# Inputs:
#   entries : Iterable[Entry]
#   capacity_by_sector : Mapping[str, float]
#
# Outputs:
#   return : list[str]
# ==============================================================================================
def sectors_without_capacity(
    entries: Iterable[Entry],
    capacity_by_sector: Mapping[str, float],
) -> list[str]:
    return sorted({e.sector_name for e in entries} - set(capacity_by_sector))

# =======================================================================================================
# Function: _window_index_range
# Description: Indexes k of the windows [origin+k*step, +window) overlapping [active_start, active_end).
#              Returns (k_min, k_max), possibly empty.
#
# Inputs:
#   active_start : datetime
#   active_end : datetime
#   origin : datetime
#   window : timedelta
#   step : timedelta
#
# Outputs:
#   return : tuple[int, int]
# =======================================================================================================
def _window_index_range(
    active_start: datetime,
    active_end: datetime,
    origin: datetime,
    window: timedelta,
    step: timedelta,
) -> tuple[int, int]:
    k_min = (active_start - window - origin) // step + 1
    k_max = -((origin - active_end) // step) - 1
    return k_min, k_max

# ==============================================================================================
# Function: calculate_demand
# Description: Demand of every sector for every sliding window.
#
# Inputs:
#   entries : Iterable[Entry]
#   capacity_by_sector : Mapping[str, float]
#   active_intervals : ActiveIntervals | None = None
#   window_minutes : float = 60
#   step_minutes : float = 5
#   scale_capacity : bool = True
#   origin : datetime | None = None
#
# Outputs:
#   return : list[Demand]
# ==============================================================================================
def calculate_demand(
    entries: Iterable[Entry],
    capacity_by_sector: Mapping[str, float],
    active_intervals: ActiveIntervals | None = None,
    window_minutes: float = 60,
    step_minutes: float = 5,
    scale_capacity: bool = True,
    origin: datetime | None = None,
) -> list[Demand]:
    if window_minutes <= 0:
        raise ValueError("window_minutes must be greater than zero")
    if step_minutes <= 0:
        raise ValueError("step_minutes must be greater than zero")

    times_by_sector: dict[str, list[datetime]] = defaultdict(list)
    first_entry: datetime | None = None
    last_entry: datetime | None = None

    for entry in entries:
        moment = entry.entry_time
        times_by_sector[entry.sector_name].append(moment)
        if first_entry is None or moment < first_entry:
            first_entry = moment
        if last_entry is None or moment > last_entry:
            last_entry = moment

    if first_entry is None:
        return []

    for times in times_by_sector.values():
        times.sort()

    window = timedelta(minutes=window_minutes)
    step = timedelta(minutes=step_minutes)

    if origin is None:
        origin = first_entry.replace(hour=0, minute=0, second=0, microsecond=0)

    last_index = (last_entry - origin) // step
    if last_index < 0:
        return []

    if active_intervals is None:
        sector_names = set(times_by_sector) & set(capacity_by_sector)
    else:
        sector_names = set(active_intervals) & set(capacity_by_sector)

    results: list[Demand] = []

    for sector_name in sorted(sector_names):
        capacity = scaled_capacity(
            capacity_by_sector[sector_name], window_minutes, scale_capacity
        )
        times = times_by_sector.get(sector_name, [])

        if active_intervals is None:
            index_ranges = [(0, last_index)]
        else:
            index_ranges = []
            for active_start, active_end in sorted(active_intervals[sector_name]):
                k_min, k_max = _window_index_range(
                    active_start, active_end, origin, window, step
                )
                index_ranges.append((max(k_min, 0), min(k_max, last_index)))

        next_index = 0 

        for k_min, k_max in index_ranges:
            k_min = max(k_min, next_index)

            for k in range(k_min, k_max + 1):
                start = origin + k * step
                end = start + window

                count = bisect_left(times, end) - bisect_left(times, start)

                results.append(
                    Demand(
                        sector_name=sector_name,
                        window_start=start,
                        window_end=end,
                        demand=count,
                        capacity=capacity,
                    )
                )

            next_index = max(next_index, k_max + 1)

    return results

# ==============================================================================================
# Function: find_overloads
# Description: Windows where demand > capacity, worst excess first.
#
# Inputs:
#   demands : Iterable[Demand]
#
# Outputs:
#   return : list[Demand]
# ==============================================================================================
def find_overloads(demands: Iterable[Demand]) -> list[Demand]:
    overloads = [d for d in demands if d.overloaded]
    overloads.sort(
        key=lambda d: (-d.excess, d.window_start, d.sector_name)
    )
    return overloads