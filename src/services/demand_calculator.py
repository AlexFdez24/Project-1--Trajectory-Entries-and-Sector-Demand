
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

# CSV capacities are declared per hour.
CAPACITY_REFERENCE_MINUTES = 60


class EntryWindowIndex:
    """Index detector output for fast GUI queries without recalculating entries."""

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
        """Number of entries whose entry_time belongs to [start, end)."""
        times = self._times.get(sector, ())
        return bisect_left(times, end) - bisect_left(times, start)

    def for_sector(self, sector: str, start: datetime, end: datetime) -> list[Entry]:
        """Entries in [start, end), sorted chronologically."""
        times = self._times.get(sector, ())
        return self._entries.get(sector, [])[bisect_left(times, start):bisect_left(times, end)]

    def demand_for_window(
        self,
        sector: str,
        start: datetime,
        end: datetime,
        hourly_capacity: float,
    ) -> Demand:
        """Demand for one selected GUI window, following calculate_demand's rules."""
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


# ---------------------------------------------------------------------------
# Opening scheme helper
# ---------------------------------------------------------------------------

def active_intervals_by_sector(
    airspace: Airspace,
    sector_names: Iterable[str] | None = None,
) -> dict[str, list[tuple[datetime, datetime]]]:
    """Merged [start, end) intervals in which each sector is active.

    Built in one pass over the opening scheme (same logic the entry detector
    uses).  If *sector_names* is None every sector referenced by a
    configuration is included.
    """
    if sector_names is None:
        names = {
            name
            for configuration in airspace.configurations.values()
            for name in configuration.sector_names
        }
    else:
        names = set(sector_names)

    return dict(_ActiveSectorSchedule(airspace, names).intervals)


# ---------------------------------------------------------------------------
# Capacity helpers
# ---------------------------------------------------------------------------

def scaled_capacity(
    hourly_capacity: float,
    window_minutes: float,
    scale_to_window: bool = True,
) -> float:
    """Capacity applicable to one integration window.

    With ``scale_to_window`` the hourly capacity is scaled proportionally
    (60 min -> unchanged, 20 min -> one third).  Without it the declared value
    is used as is for any window length.
    """
    if not scale_to_window:
        return float(hourly_capacity)

    # multiply first: exact for the usual integer cases (e.g. 30 * 20 / 60)
    return hourly_capacity * window_minutes / CAPACITY_REFERENCE_MINUTES


def sectors_without_capacity(
    entries: Iterable[Entry],
    capacity_by_sector: Mapping[str, float],
) -> list[str]:
    """Sectors that have entries but no valid capacity (they are omitted)."""
    return sorted({e.sector_name for e in entries} - set(capacity_by_sector))


# ---------------------------------------------------------------------------
# Window index maths
# ---------------------------------------------------------------------------

def _window_index_range(
    active_start: datetime,
    active_end: datetime,
    origin: datetime,
    window: timedelta,
    step: timedelta,
) -> tuple[int, int]:
    """Indexes k of the windows [origin+k*step, +window) overlapping
    [active_start, active_end).  Returns (k_min, k_max), possibly empty."""
    # start_k < active_end   and   start_k + window > active_start
    k_min = (active_start - window - origin) // step + 1
    k_max = -((origin - active_end) // step) - 1  # ceil(.) - 1
    return k_min, k_max


# ---------------------------------------------------------------------------
# Demand
# ---------------------------------------------------------------------------

def calculate_demand(
    entries: Iterable[Entry],
    capacity_by_sector: Mapping[str, float],
    active_intervals: ActiveIntervals | None = None,
    window_minutes: float = 60,
    step_minutes: float = 5,
    scale_capacity: bool = True,
    origin: datetime | None = None,
) -> list[Demand]:
    """Demand of every sector for every sliding window.

    Parameters
    ----------
    entries
        Output of ``detect_entries``.
    capacity_by_sector
        Valid hourly capacities (sector -> capacity).  Sectors that are not in
        here are omitted from the result.
    active_intervals
        sector -> [(start, end)] opening-scheme intervals (see
        ``active_intervals_by_sector``).  Only windows overlapping them are
        produced and only sectors present in it are evaluated.  If None, every
        sector with entries gets all the windows.
    window_minutes, step_minutes
        Integration window and sliding step.
    scale_capacity
        Scale the hourly capacity to the window length (see ``scaled_capacity``).
    origin
        First window start.  Default: 00:00 of the first entry's day.

    Returns
    -------
    list[Demand] sorted by (sector, window start).
    """
    if window_minutes <= 0:
        raise ValueError("window_minutes must be greater than zero")
    if step_minutes <= 0:
        raise ValueError("step_minutes must be greater than zero")

    # entry times per sector, sorted -> counting a window is two bisects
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

    # windows starting after the last entry cannot contain any entry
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

        next_index = 0  # avoids duplicating windows shared by two intervals

        for k_min, k_max in index_ranges:
            k_min = max(k_min, next_index)

            for k in range(k_min, k_max + 1):
                start = origin + k * step
                end = start + window

                # half-open [start, end)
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


# ---------------------------------------------------------------------------
# Overloads
# ---------------------------------------------------------------------------

def find_overloads(demands: Iterable[Demand]) -> list[Demand]:
    """Windows where demand > capacity, worst excess first."""
    overloads = [d for d in demands if d.overloaded]
    overloads.sort(
        key=lambda d: (-d.excess, d.window_start, d.sector_name)
    )
    return overloads
