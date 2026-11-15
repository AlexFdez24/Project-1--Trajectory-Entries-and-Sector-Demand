from bisect import bisect_right
from collections import defaultdict
from datetime import datetime
from typing import Callable

import numpy as np
from shapely import linestrings
from shapely.geometry import GeometryCollection, LineString, MultiLineString, box
from shapely.strtree import STRtree
from shapely.prepared import prep

from src.models.entry import Entry
from src.models.sectors import Airspace, OperationalSector, Volume
from src.models.trajectory import TrajectorySegment


Interval = tuple[float, float]

# ======================================================================================================
# Class: _PreparedVolume
# Description: Stores preprocessed polygon and vertical-limit data for fast sector intersection tests.
#
# Attributes:
#   volume   : Source sector volume.
#   bottom   : Lower flight-level boundary.
#   top      : Upper flight-level boundary.
#   prepared : Prepared geometry used for efficient spatial tests.
#   bbox     : Horizontal bounding box used to filter spatial candidates.
# ======================================================================================================
class _PreparedVolume:
    def __init__(self, volume: Volume):
        self.volume = volume
        self.bottom = volume.bottom_level
        self.top = volume.top_level

        polygon = volume.polygon
        self.prepared = prep(polygon)
        self.bbox = polygon.bounds

# ==============================================================================================
# Class: _PreparedSector
# Description: Stores the prepared geometry and volumes associated with one sector.
#
# Attributes:
#   name    : Sector name.
#   volumes : Prepared volumes belonging to the sector.
#   bottom  : Lower flight-level boundary.
#   top     : Upper flight-level boundary.
#   bbox    : Horizontal bounding box used to filter spatial candidates.
# ==============================================================================================
class _PreparedSector:
    def __init__(self, sector: OperationalSector):
        self.name = sector.name
        self.volumes = [_PreparedVolume(volume) for volume in sector.volumes]

        if self.volumes:
            self.bottom = min(volume.bottom for volume in self.volumes)
            self.top = max(volume.top for volume in self.volumes)
            self.bbox = (
                min(volume.bbox[0] for volume in self.volumes),
                min(volume.bbox[1] for volume in self.volumes),
                max(volume.bbox[2] for volume in self.volumes),
                max(volume.bbox[3] for volume in self.volumes),
            )
        else:
            self.bottom = 0.0
            self.top = 0.0
            self.bbox = (0.0, 0.0, 0.0, 0.0)

# ===================================================================================================
# Class: _SectorSpatialIndex
# Description: Provides spatial candidate lookup for trajectory segments against sector footprints.
#
# Attributes:
#   names : Names of sectors included in the spatial index [list[str]].
#   tree  : Spatial tree used to retrieve nearby sector geometries.
# ===================================================================================================
class _SectorSpatialIndex:
    def __init__(self, sectors: dict[str, _PreparedSector]):
        self.names: list[str] = []
        envelopes = []

        for name, sector in sectors.items():
            if not sector.volumes:
                continue
            self.names.append(name)
            envelopes.append(box(*sector.bbox))

        self.tree = STRtree(envelopes) if envelopes else None

    def query_all(self, trajectories) -> tuple[list[LineString], list[list[str]]]:
        coordinates = []

        for trajectory in trajectories:
            for segment in trajectory.segments:
                coordinates.append(
                    (
                        (segment.lon_begin, segment.lat_begin),
                        (segment.lon_end, segment.lat_end),
                    )
                )

        if not coordinates:
            return [], []

        lines = linestrings(np.asarray(coordinates, dtype=np.float64))
        candidates: list[list[str]] = [[] for _ in range(len(coordinates))]

        if self.tree is not None:
            pairs = self.tree.query(lines)
            for segment_index, sector_index in zip(pairs[0], pairs[1]):
                candidates[int(segment_index)].append(
                    self.names[int(sector_index)]
                )

        return list(lines), candidates

# ===============================================================================================================
# Class: _ActiveSectorSchedule
# Description: Precomputes COS/CFG activation periods and provides time-based sector activity queries.
#
# Attributes:
#   intervals       : Active time intervals grouped by sector name [dict[str, list[tuple[datetime, datetime]]]].
#   interval_starts : Start timestamps corresponding to the active intervals [dict[str, list[datetime]]].
#   slice_starts    : Start timestamps of schedule slices [list[datetime]].
#   slice_ends      : End timestamps of schedule slices [list[datetime]].
#   slice_sectors   : Sets of sectors active in each schedule slice [list[frozenset[str]]].
# ===============================================================================================================
class _ActiveSectorSchedule:
    def __init__(self, airspace: Airspace, sector_names: set[str]):
        raw_intervals: dict[str, list[tuple[datetime, datetime]]] = {
            name: [] for name in sector_names
        }

        for period in airspace.opening_periods:
            config = airspace.configurations.get(
                (period.acc_name, period.configuration_name)
            )
            if config is None:
                continue

            start = period.start
            end = period.end

            for name in config.sector_names:
                if name in raw_intervals:
                    raw_intervals[name].append((start, end))

        self.intervals: dict[str, list[tuple[datetime, datetime]]] = {}
        self.interval_starts: dict[str, list[datetime]] = {}

        for name, intervals in raw_intervals.items():
            merged = self._merge_datetime_intervals(intervals)
            self.intervals[name] = merged
            self.interval_starts[name] = [start for start, _ in merged]

        self.slice_starts: list[datetime] = []
        self.slice_ends: list[datetime] = []
        self.slice_sectors: list[frozenset[str]] = []
        self._build_timeline()

    @staticmethod
    def _merge_datetime_intervals(
        intervals: list[tuple[datetime, datetime]],
    ) -> list[tuple[datetime, datetime]]:
        if not intervals:
            return []

        intervals.sort(key=lambda item: item[0])
        merged = [intervals[0]]

        for start, end in intervals[1:]:
            previous_start, previous_end = merged[-1]
            if start <= previous_end:
                merged[-1] = (previous_start, max(previous_end, end))
            else:
                merged.append((start, end))

        return merged

    def _build_timeline(self) -> None:
        events: dict[datetime, list[set[str]]] = defaultdict(
            lambda: [set(), set()]
        )

        for name, intervals in self.intervals.items():
            for start, end in intervals:
                events[start][1].add(name)
                events[end][0].add(name)

        times = sorted(events)
        if len(times) < 2:
            return

        active: set[str] = set()

        for index, moment in enumerate(times[:-1]):
            ending, starting = events[moment]
            active.difference_update(ending)
            active.update(starting)

            next_moment = times[index + 1]
            if active and next_moment > moment:
                self.slice_starts.append(moment)
                self.slice_ends.append(next_moment)
                self.slice_sectors.append(frozenset(active))

    def active_between(self, start: datetime, end: datetime) -> frozenset[str] | set[str]:
        if end < start:
            start, end = end, start

        if not self.slice_starts:
            return frozenset()

        if start == end:
            index = bisect_right(self.slice_starts, start) - 1
            if index >= 0 and start < self.slice_ends[index]:
                return self.slice_sectors[index]
            return frozenset()

        index = bisect_right(self.slice_ends, start)
        if index >= len(self.slice_starts) or self.slice_starts[index] >= end:
            return frozenset()

        if (
            index + 1 >= len(self.slice_starts)
            or self.slice_starts[index + 1] >= end
        ):
            return self.slice_sectors[index]

        result: set[str] = set()
        while index < len(self.slice_starts) and self.slice_starts[index] < end:
            result.update(self.slice_sectors[index])
            index += 1
        return result

    def is_active(self, sector_name: str, moment: datetime) -> bool:
        intervals = self.intervals.get(sector_name, [])
        if not intervals:
            return False

        starts = self.interval_starts[sector_name]
        index = bisect_right(starts, moment) - 1
        if index < 0:
            return False

        start, end = intervals[index]
        return start <= moment < end

    def active_period(
        self,
        sector_name: str,
        moment: datetime,
    ) -> tuple[datetime, datetime] | None:
        intervals = self.intervals.get(sector_name, [])
        if not intervals:
            return None

        starts = self.interval_starts[sector_name]
        index = bisect_right(starts, moment) - 1
        if index < 0:
            return None

        start, end = intervals[index]
        if start <= moment < end:
            return start, end
        return None

# ==============================================================================================
# Function: _merge_intervals
# Description: Merges overlapping or contiguous time or parameter intervals.
#
# Inputs:
#   intervals : list[Interval]
#   tolerance : float = 1e-09
#
# Outputs:
#   return : list[Interval]
# ==============================================================================================
def _merge_intervals(
    intervals: list[Interval],
    tolerance: float = 1e-9,
) -> list[Interval]:
    if not intervals:
        return []

    intervals = sorted(intervals)
    merged = [intervals[0]]

    for start, end in intervals[1:]:
        previous_start, previous_end = merged[-1]

        if start <= previous_end + tolerance:
            merged[-1] = (previous_start, max(previous_end, end))
        else:
            merged.append((start, end))

    return merged

# ==============================================================================================
# Function: _line_parts
# Description: Splits or extracts the relevant parts of a trajectory line.
#
# Inputs:
#   geometry : not specified
#
# Outputs:
#   return : list[LineString]
# ==============================================================================================
def _line_parts(geometry) -> list[LineString]:
    if geometry.is_empty:
        return []

    if isinstance(geometry, LineString):
        return [geometry]

    if isinstance(geometry, MultiLineString):
        return list(geometry.geoms)

    if isinstance(geometry, GeometryCollection):
        parts = []
        for geometry_part in geometry.geoms:
            parts.extend(_line_parts(geometry_part))
        return parts

    return []

# ==============================================================================================
# Function: _bboxes_overlap
# Description: Checks whether two axis-aligned bounding boxes overlap.
#
# Inputs:
#   first : tuple[float, float, float, float]
#   second : tuple[float, float, float, float]
#
# Outputs:
#   return : bool
# ==============================================================================================
def _bboxes_overlap(
    first: tuple[float, float, float, float],
    second: tuple[float, float, float, float],
) -> bool:
    return not (
        first[2] < second[0]
        or first[0] > second[2]
        or first[3] < second[1]
        or first[1] > second[3]
    )

# ==============================================================================================
# Function: _horizontal_intervals
# Description: Calculates the segment parameter intervals inside the horizontal footprint.
#
# Inputs:
#   line : LineString
#   line_bbox : tuple[float, float, float, float]
#   x0 : float
#   y0 : float
#   dx : float
#   dy : float
#   length_squared : float
#   volume : _PreparedVolume
#
# Outputs:
#   return : list[Interval]
# ==============================================================================================
def _horizontal_intervals(
    line: LineString,
    line_bbox: tuple[float, float, float, float],
    x0: float,
    y0: float,
    dx: float,
    dy: float,
    length_squared: float,
    volume: _PreparedVolume,
) -> list[Interval]:
    if not _bboxes_overlap(line_bbox, volume.bbox):
        return []

    if not volume.prepared.intersects(line):
        return []

    intersection = line.intersection(volume.volume.polygon)
    intervals = []

    for part in _line_parts(intersection):
        coordinates = list(part.coords)
        if len(coordinates) < 2:
            continue

        first_x, first_y = coordinates[0][:2]
        last_x, last_y = coordinates[-1][:2]

        u_start = (
            (first_x - x0) * dx + (first_y - y0) * dy
        ) / length_squared
        u_end = (
            (last_x - x0) * dx + (last_y - y0) * dy
        ) / length_squared

        start, end = sorted((u_start, u_end))
        start = max(0.0, min(1.0, start))
        end = max(0.0, min(1.0, end))

        if end > start:
            intervals.append((start, end))

    return _merge_intervals(intervals)

# ==============================================================================================
# Function: _vertical_intervals
# Description: Calculates the segment parameter intervals satisfying the vertical limits.
#
# Inputs:
#   start_fl : float
#   end_fl : float
#   bottom_fl : float
#   top_fl : float
#
# Outputs:
#   return : list[Interval]
# ==============================================================================================
def _vertical_intervals(
    start_fl: float,
    end_fl: float,
    bottom_fl: float,
    top_fl: float,
) -> list[Interval]:
    bottom, top = sorted((bottom_fl, top_fl))
    delta_fl = end_fl - start_fl

    if delta_fl == 0:
        if bottom <= start_fl <= top:
            return [(0.0, 1.0)]
        return []

    u1 = (bottom - start_fl) / delta_fl
    u2 = (top - start_fl) / delta_fl

    start = max(0.0, min(u1, u2))
    end = min(1.0, max(u1, u2))

    if end <= start:
        return []

    return [(start, end)]

# ====================================================================================================
# Function: _combine_intervals
# Description: Combines horizontal and vertical intervals to obtain three-dimensional intersections.
#
# Inputs:
#   horizontal : list[Interval]
#   vertical : list[Interval]
#
# Outputs:
#   return : list[Interval]
# ====================================================================================================
def _combine_intervals(
    horizontal: list[Interval],
    vertical: list[Interval],
) -> list[Interval]:
    intervals = []

    for horizontal_start, horizontal_end in horizontal:
        for vertical_start, vertical_end in vertical:
            start = max(horizontal_start, vertical_start)
            end = min(horizontal_end, vertical_end)

            if end > start:
                intervals.append((start, end))

    return _merge_intervals(intervals)

# ==============================================================================================
# Function: _segment_sector_intervals
# Description: Calculates the portions of a trajectory segment that lie inside a sector.
#
# Inputs:
#   segment : TrajectorySegment
#   sector : _PreparedSector
#   line : LineString
#   line_bbox : tuple[float, float, float, float]
#   x0 : float
#   y0 : float
#   dx : float
#   dy : float
#   length_squared : float
#
# Outputs:
#   return : list[Interval]
# ==============================================================================================
def _segment_sector_intervals(
    segment: TrajectorySegment,
    sector: _PreparedSector,
    line: LineString,
    line_bbox: tuple[float, float, float, float],
    x0: float,
    y0: float,
    dx: float,
    dy: float,
    length_squared: float,
) -> list[Interval]:
    if length_squared == 0:
        return []

    if not _bboxes_overlap(line_bbox, sector.bbox):
        return []

    lower_fl = min(segment.fl_begin, segment.fl_end)
    upper_fl = max(segment.fl_begin, segment.fl_end)
    if upper_fl < sector.bottom or lower_fl > sector.top:
        return []

    intervals = []

    for volume in sector.volumes:
        if upper_fl < volume.bottom or lower_fl > volume.top:
            continue

        horizontal = _horizontal_intervals(
            line,
            line_bbox,
            x0,
            y0,
            dx,
            dy,
            length_squared,
            volume,
        )
        if not horizontal:
            continue

        vertical = _vertical_intervals(
            segment.fl_begin,
            segment.fl_end,
            volume.bottom,
            volume.top,
        )
        if not vertical:
            continue

        intervals.extend(_combine_intervals(horizontal, vertical))

    return _merge_intervals(intervals)

# ==============================================================================================
# Function: _segment_time
# Description: Converts a segment parameter into its corresponding timestamp.
#
# Inputs:
#   segment : TrajectorySegment
#   u : float
#
# Outputs:
#   return : datetime
# ==============================================================================================
def _segment_time(segment: TrajectorySegment, u: float) -> datetime:
    start = datetime.combine(segment.date_begin, segment.time_begin)
    end = datetime.combine(segment.date_end, segment.time_end)
    return start + (end - start) * u

# =======================================================================================================
# Function: _close_at_deactivation
# Description: End every visit when its sector stops being active. An entry always starts while its
#              sector is open. The visit ends at whichever comes first: the aircraft leaving the sector,
#              or the sector being deactivated. Exit = min(geometric exit, end of the active period).
#
# Inputs:
#   entries : list[Entry]
#   schedule : _ActiveSectorSchedule
#
# Outputs:
#   return : list[Entry]
# =======================================================================================================
def _close_at_deactivation(
    entries: list[Entry],
    schedule: _ActiveSectorSchedule,
) -> list[Entry]:
    closed: list[Entry] = []

    for entry in entries:
        period = schedule.active_period(entry.sector_name, entry.entry_time)

        if period is not None and entry.exit_time > period[1]:
            exit_time = period[1]
            entry = Entry(
                flight_identifier=entry.flight_identifier,
                call_sign=entry.call_sign,
                sector_name=entry.sector_name,
                entry_time=entry.entry_time,
                exit_time=exit_time,
                duration_seconds=(exit_time - entry.entry_time).total_seconds(),
            )

        closed.append(entry)

    return closed

# ======================================================================================================
# Function: _merge_entries
# Description: Joins consecutive visits according to the configured re-entry time and sector schedule.
#
# Inputs:
#   entries : list[Entry]
#   reentry_time_seconds : float
#   schedule : _ActiveSectorSchedule | None = None
#
# Outputs:
#   return : list[Entry]
# ======================================================================================================
def _merge_entries(
    entries: list[Entry],
    reentry_time_seconds: float,
    schedule: _ActiveSectorSchedule | None = None,
) -> list[Entry]:
    if not entries:
        return []

    entries = sorted(
        entries,
        key=lambda entry: (
            entry.flight_identifier,
            entry.sector_name,
            entry.entry_time,
        ),
    )

    merged = []
    current = entries[0]

    for entry in entries[1:]:
        same_flight = entry.flight_identifier == current.flight_identifier
        same_sector = entry.sector_name == current.sector_name

        if same_flight and same_sector:
            gap = (entry.entry_time - current.exit_time).total_seconds()
            same_visit = (
                gap <= 1e-6
                or (reentry_time_seconds > 0 and gap < reentry_time_seconds)
            )

            if same_visit and schedule is not None:
                same_visit = (
                    schedule.active_period(current.sector_name, current.entry_time)
                    == schedule.active_period(entry.sector_name, entry.entry_time)
                )

            if same_visit:
                exit_time = max(current.exit_time, entry.exit_time)
                current = Entry(
                    flight_identifier=current.flight_identifier,
                    call_sign=current.call_sign,
                    sector_name=current.sector_name,
                    entry_time=current.entry_time,
                    exit_time=exit_time,
                    duration_seconds=(exit_time - current.entry_time).total_seconds(),
                )
                continue

        merged.append(current)
        current = entry

    merged.append(current)
    return merged

# ==============================================================================================
# Function: _close_pending_entry
# Description: Closes a pending sector visit and appends the completed entry to the results.
#
# Inputs:
#   entries : list[Entry]
#   pending : dict
#   sector_name : str
#   exit_time : datetime
#
# Outputs:
#   return : not specified
# ==============================================================================================
def _close_pending_entry(
    entries: list[Entry],
    pending: dict,
    sector_name: str,
    exit_time: datetime,
):
    entry_time = pending["entry_time"]
    if exit_time <= entry_time:
        return

    entries.append(
        Entry(
            flight_identifier=pending["flight_identifier"],
            call_sign=pending["call_sign"],
            sector_name=sector_name,
            entry_time=entry_time,
            exit_time=exit_time,
            duration_seconds=(exit_time - entry_time).total_seconds(),
        )
    )

# ==============================================================================================
# Function: detect_entries
# Description: Detects aircraft entries into active sectors along the supplied trajectories.
#
# Inputs:
#   trajectories : not specified
#   airspace : Airspace
#   sector_names : list[str] | None = None
#   minimum_time_seconds : float = 0
#   reentry_time_seconds : float = 0
#   progress_callback : Callable[[int], None] | None = None
#
# Outputs:
#   return : list[Entry]
# ==============================================================================================
def detect_entries(
    trajectories,
    airspace: Airspace,
    sector_names: list[str] | None = None,
    minimum_time_seconds: float = 0,
    reentry_time_seconds: float = 0,
    progress_callback: Callable[[int], None] | None = None,
) -> list[Entry]:
    if progress_callback is not None:
        progress_callback(0)

    if sector_names is None:
        candidate_names = {
            name
            for configuration in airspace.configurations.values()
            for name in configuration.sector_names
        }
    else:
        candidate_names = set(sector_names)

    prepared_sectors: dict[str, _PreparedSector] = {}
    for name in candidate_names:
        sector = airspace.operational_sector(name)
        if sector is not None:
            prepared_sectors[name] = _PreparedSector(sector)

    if progress_callback is not None:
        progress_callback(5)

    schedule = _ActiveSectorSchedule(airspace, set(prepared_sectors))
    spatial_index = _SectorSpatialIndex(prepared_sectors)
    segment_lines, spatial_candidates = spatial_index.query_all(trajectories)
    if progress_callback is not None:
        progress_callback(15)

    try:
        total_trajectories = len(trajectories)
    except TypeError:
        total_trajectories = 0
    last_progress = 15

    OUTSIDE = 0
    IGNORED = 1
    TRACKED = 2
    tolerance = 1e-9

    entries: list[Entry] = []

    segment_index = 0

    for completed, trajectory in enumerate(trajectories, start=1):
        states: dict[str, int] = {}
        pending_entries: dict[str, dict] = {}

        checked_in_previous_segment: set[str] = set()

        departure_phase = True

        for segment in trajectory.segments:
            is_departure_segment = departure_phase
            if (
                segment.lon_begin != segment.lon_end
                or segment.lat_begin != segment.lat_end
            ):
                departure_phase = False

            line = segment_lines[segment_index]
            candidate_names = spatial_candidates[segment_index]
            segment_index += 1

            segment_start = datetime.combine(segment.date_begin, segment.time_begin)
            segment_end = datetime.combine(segment.date_end, segment.time_end)
            active_sectors = schedule.active_between(segment_start, segment_end)

            sectors_to_check = [
                name for name in candidate_names if name in active_sectors
            ]
            if states:
                seen = set(sectors_to_check)
                sectors_to_check.extend(
                    name for name in states if name not in seen
                )

            if not sectors_to_check:
                checked_in_previous_segment = set()
                continue

            checked_in_this_segment: set[str] = set()

            x0 = segment.lon_begin
            y0 = segment.lat_begin
            x1 = segment.lon_end
            y1 = segment.lat_end
            dx = x1 - x0
            dy = y1 - y0
            length_squared = dx * dx + dy * dy

            if length_squared == 0:
                continue

            line_bbox = (
                min(x0, x1),
                min(y0, y1),
                max(x0, x1),
                max(y0, y1),
            )
            segment_duration = segment_end - segment_start

            for sector_name in sectors_to_check:
                sector = prepared_sectors.get(sector_name)
                if sector is None:
                    continue

                was_checked_before = sector_name in checked_in_previous_segment
                checked_in_this_segment.add(sector_name)

                intervals = _segment_sector_intervals(
                    segment,
                    sector,
                    line,
                    line_bbox,
                    x0,
                    y0,
                    dx,
                    dy,
                    length_squared,
                )

                state = states.get(sector_name, OUTSIDE)

                if not intervals:
                    if state == TRACKED:
                        pending = pending_entries.pop(sector_name, None)
                        if pending is not None:
                            _close_pending_entry(
                                entries,
                                pending,
                                sector_name,
                                pending["last_inside_time"],
                            )

                    states.pop(sector_name, None)
                    continue

                for u_entry, u_exit in intervals:
                    interval_entry = segment_start + segment_duration * u_entry
                    interval_exit = segment_start + segment_duration * u_exit

                    starts_inside = u_entry <= tolerance
                    exits_here = u_exit < 1.0 - tolerance

                    if state == TRACKED:
                        if starts_inside:
                            pending = pending_entries[sector_name]
                            pending["last_inside_time"] = interval_exit

                            if exits_here:
                                pending = pending_entries.pop(sector_name)
                                _close_pending_entry(
                                    entries,
                                    pending,
                                    sector_name,
                                    interval_exit,
                                )
                                state = OUTSIDE
                            else:
                                state = TRACKED

                            continue

                        pending = pending_entries.pop(sector_name, None)
                        if pending is not None:
                            _close_pending_entry(
                                entries,
                                pending,
                                sector_name,
                                pending["last_inside_time"],
                            )
                        state = OUTSIDE

                    if state == IGNORED:
                        if starts_inside:
                            state = OUTSIDE if exits_here else IGNORED
                            continue
                        state = OUTSIDE

                    if (
                        starts_inside
                        and not was_checked_before
                        and not is_departure_segment
                    ):
                        state = OUTSIDE if exits_here else IGNORED
                        continue

                    if not schedule.is_active(sector_name, interval_entry):
                        state = OUTSIDE if exits_here else IGNORED
                        continue

                    if exits_here:
                        entries.append(
                            Entry(
                                flight_identifier=segment.flight_identifier,
                                call_sign=segment.call_sign,
                                sector_name=sector_name,
                                entry_time=interval_entry,
                                exit_time=interval_exit,
                                duration_seconds=(
                                    interval_exit - interval_entry
                                ).total_seconds(),
                            )
                        )
                        state = OUTSIDE
                    else:
                        pending_entries[sector_name] = {
                            "flight_identifier": segment.flight_identifier,
                            "call_sign": segment.call_sign,
                            "entry_time": interval_entry,
                            "last_inside_time": interval_exit,
                        }
                        state = TRACKED

                if state == OUTSIDE:
                    states.pop(sector_name, None)
                else:
                    states[sector_name] = state

            checked_in_previous_segment = checked_in_this_segment

        for sector_name, pending in pending_entries.items():
            _close_pending_entry(
                entries,
                pending,
                sector_name,
                pending["last_inside_time"],
            )

        if progress_callback is not None and total_trajectories:
            percentage = 15 + 80 * completed // total_trajectories
            if percentage > last_progress:
                progress_callback(percentage)
                last_progress = percentage

    if progress_callback is not None:
        progress_callback(97)

    entries = _close_at_deactivation(entries, schedule)
    entries = _merge_entries(entries, reentry_time_seconds, schedule)

    result = [
        entry
        for entry in entries
        if entry.duration_seconds >= minimum_time_seconds
    ]
    if progress_callback is not None:
        progress_callback(100)
    return result