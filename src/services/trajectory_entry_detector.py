from datetime import datetime

from shapely.geometry import (
    GeometryCollection,
    LineString,
    MultiLineString,
    Point,
)
from shapely.prepared import prep

from src.models.entry import Entry
from src.models.sectors import Airspace, OperationalSector, Volume
from src.models.trajectory import TrajectorySegment


Interval = tuple[float, float]


class _PreparedVolume:
    def __init__(self, volume: Volume):
        self.volume = volume
        self.bottom = volume.bottom_level
        self.top = volume.top_level

        polygon = volume.polygon
        self.prepared = prep(polygon)
        self.bbox = polygon.bounds


class _PreparedSector:
    def __init__(self, sector: OperationalSector):
        self.name = sector.name
        self.volumes = [
            _PreparedVolume(volume)
            for volume in sector.volumes
        ]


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
            merged[-1] = (
                previous_start,
                max(previous_end, end),
            )
        else:
            merged.append((start, end))

    return merged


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


def _horizontal_intervals(
    line: LineString,
    volume: _PreparedVolume,
) -> list[Interval]:
    if line.length == 0:
        return []

    line_min_x, line_min_y, line_max_x, line_max_y = line.bounds
    min_x, min_y, max_x, max_y = volume.bbox

    if (
        line_max_x < min_x
        or line_min_x > max_x
        or line_max_y < min_y
        or line_min_y > max_y
    ):
        return []

    if not volume.prepared.intersects(line):
        return []

    intersection = line.intersection(volume.volume.polygon)

    intervals = []

    for part in _line_parts(intersection):
        coordinates = list(part.coords)

        if len(coordinates) < 2:
            continue

        u_start = line.project(
            Point(coordinates[0]),
            normalized=True,
        )

        u_end = line.project(
            Point(coordinates[-1]),
            normalized=True,
        )

        start, end = sorted((u_start, u_end))

        if end > start:
            intervals.append((start, end))

    return _merge_intervals(intervals)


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


def _combine_intervals(
    horizontal: list[Interval],
    vertical: list[Interval],
) -> list[Interval]:
    intervals = []

    for horizontal_start, horizontal_end in horizontal:
        for vertical_start, vertical_end in vertical:
            start = max(
                horizontal_start,
                vertical_start,
            )

            end = min(
                horizontal_end,
                vertical_end,
            )

            if end > start:
                intervals.append((start, end))

    return _merge_intervals(intervals)


def _segment_sector_intervals(
    segment: TrajectorySegment,
    sector: _PreparedSector,
) -> list[Interval]:
    line = LineString(
        [
            (segment.lon_begin, segment.lat_begin),
            (segment.lon_end, segment.lat_end),
        ]
    )

    intervals = []

    for volume in sector.volumes:
        horizontal = _horizontal_intervals(
            line,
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

        intervals.extend(
            _combine_intervals(
                horizontal,
                vertical,
            )
        )

    return _merge_intervals(intervals)


def _segment_time(
    segment: TrajectorySegment,
    u: float,
) -> datetime:
    start = datetime.combine(
        segment.date_begin,
        segment.time_begin,
    )

    end = datetime.combine(
        segment.date_end,
        segment.time_end,
    )

    return start + (end - start) * u


def _merge_entries(
    entries: list[Entry],
    reentry_time_seconds: float,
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
        same_flight = (
            entry.flight_identifier
            == current.flight_identifier
        )

        same_sector = (
            entry.sector_name
            == current.sector_name
        )

        if same_flight and same_sector:
            gap = (
                entry.entry_time
                - current.exit_time
            ).total_seconds()

            same_visit = (
                gap <= 1e-6
                or (
                    reentry_time_seconds > 0
                    and gap < reentry_time_seconds
                )
            )

            if same_visit:
                exit_time = max(
                    current.exit_time,
                    entry.exit_time,
                )

                current = Entry(
                    flight_identifier=current.flight_identifier,
                    call_sign=current.call_sign,
                    sector_name=current.sector_name,
                    entry_time=current.entry_time,
                    exit_time=exit_time,
                    duration_seconds=(
                        exit_time
                        - current.entry_time
                    ).total_seconds(),
                )

                continue

        merged.append(current)
        current = entry

    merged.append(current)

    return merged


def detect_entries(
    trajectories,
    airspace: Airspace,
    sector_names: list[str] | None = None,
    minimum_time_seconds: float = 0,
    reentry_time_seconds: float = 0,
) -> list[Entry]:

    if sector_names is None:
        candidate_names = (
            set(airspace.elementary_sectors)
            | set(airspace.collapsed_sectors)
        )
    else:
        candidate_names = set(sector_names)

    prepared_sectors = {}

    for name in candidate_names:
        sector = airspace.operational_sector(name)

        if sector is not None:
            prepared_sectors[name] = _PreparedSector(
                sector
            )

    active_cache: dict[datetime, list[str]] = {}

    def active_at(moment: datetime) -> list[str]:
        key = moment.replace(microsecond=0)

        if key not in active_cache:
            active_cache[key] = [
                name
                for name in airspace.active_sector_names(key)
                if name in prepared_sectors
            ]

        return active_cache[key]

    entries = []

    for trajectory in trajectories:
        for segment in trajectory.segments:

            segment_start = datetime.combine(
                segment.date_begin,
                segment.time_begin,
            )

            segment_end = datetime.combine(
                segment.date_end,
                segment.time_end,
            )

            segment_middle = (
                segment_start
                + (segment_end - segment_start) / 2
            )

            active_names = (
                set(active_at(segment_start))
                | set(active_at(segment_middle))
                | set(active_at(segment_end))
            )

            for sector_name in active_names:
                sector = prepared_sectors[sector_name]

                intervals = _segment_sector_intervals(
                    segment,
                    sector,
                )

                for u_entry, u_exit in intervals:
                    entry_time = _segment_time(
                        segment,
                        u_entry,
                    )

                    exit_time = _segment_time(
                        segment,
                        u_exit,
                    )

                    if sector_name not in active_at(entry_time):
                        continue

                    entries.append(
                        Entry(
                            flight_identifier=segment.flight_identifier,
                            call_sign=segment.call_sign,
                            sector_name=sector_name,
                            entry_time=entry_time,
                            exit_time=exit_time,
                            duration_seconds=(
                                exit_time - entry_time
                            ).total_seconds(),
                        )
                    )

    entries = _merge_entries(
        entries,
        reentry_time_seconds,
    )

    return [
        entry
        for entry in entries
        if entry.duration_seconds >= minimum_time_seconds
    ]