"""
Detect trajectory entries / exits through operational sectors.

Optimised with:
  • STRtree spatial index on volume polygons  – O(log V) instead of O(V)
  • Pre-computed opening-period lookup        – no OperationalSector construction per query
  • LineString cached per segment              – built once, reused for all sectors
  • Default to configuration-referenced sectors only
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

from shapely import STRtree
from shapely.geometry import (
    GeometryCollection,
    LineString,
    MultiLineString,
    Point,
)
from shapely.prepared import prep

from src.models.entry import Entry
from src.models.sectors import Airspace, OperationalSector, Volume


Interval = tuple[float, float]


# ──────────────────────────────────────────────────────────────
# Prepared wrappers
# ──────────────────────────────────────────────────────────────

class _PreparedVolume:
    __slots__ = ("volume", "bottom", "top", "prepared", "bbox")

    def __init__(self, volume: Volume):
        self.volume = volume
        self.bottom = volume.bottom_level
        self.top = volume.top_level
        polygon = volume.polygon
        self.prepared = prep(polygon)
        self.bbox = polygon.bounds


class _PreparedSector:
    __slots__ = ("name", "volumes")

    def __init__(self, sector: OperationalSector):
        self.name = sector.name
        self.volumes = [_PreparedVolume(v) for v in sector.volumes]


# ──────────────────────────────────────────────────────────────
# Interval helpers
# ──────────────────────────────────────────────────────────────

def _merge_intervals(
    intervals: list[Interval],
    tolerance: float = 1e-9,
) -> list[Interval]:
    if not intervals:
        return []
    intervals = sorted(intervals)
    merged = [intervals[0]]
    for start, end in intervals[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end + tolerance:
            merged[-1] = (prev_start, max(prev_end, end))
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
        for part in geometry.geoms:
            parts.extend(_line_parts(part))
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
        coords = list(part.coords)
        if len(coords) < 2:
            continue
        u_start = line.project(Point(coords[0]), normalized=True)
        u_end = line.project(Point(coords[-1]), normalized=True)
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
    for h_start, h_end in horizontal:
        for v_start, v_end in vertical:
            start = max(h_start, v_start)
            end = min(h_end, v_end)
            if end > start:
                intervals.append((start, end))
    return _merge_intervals(intervals)


# ──────────────────────────────────────────────────────────────
# Segment-level helpers
# ──────────────────────────────────────────────────────────────

def _volumes_intervals(
    line: LineString,
    fl_begin: float,
    fl_end: float,
    volumes: list[_PreparedVolume],
) -> list[Interval]:
    """Time-inside intervals for a segment *line* across candidate *volumes*."""
    if line.length == 0:
        return []

    intervals: list[Interval] = []
    for volume in volumes:
        horizontal = _horizontal_intervals(line, volume)
        if not horizontal:
            continue
        vertical = _vertical_intervals(fl_begin, fl_end, volume.bottom, volume.top)
        if not vertical:
            continue
        intervals.extend(_combine_intervals(horizontal, vertical))

    return _merge_intervals(intervals)


def _segment_sector_intervals(
    segment,
    sector: _PreparedSector,
) -> list[Interval]:
    """Compute intervals for a full segment against a sector (all volumes)."""
    line = LineString([
        (segment.lon_begin, segment.lat_begin),
        (segment.lon_end, segment.lat_end),
    ])
    return _volumes_intervals(line, segment.fl_begin, segment.fl_end, sector.volumes)


def _segment_time(segment, u: float) -> datetime:
    start = datetime.combine(segment.date_begin, segment.time_begin)
    end = datetime.combine(segment.date_end, segment.time_end)
    return start + (end - start) * u


def _merge_entries(
    entries: list[Entry],
    reentry_time_seconds: float,
) -> list[Entry]:
    if not entries:
        return []

    entries = sorted(
        entries,
        key=lambda e: (e.flight_identifier, e.sector_name, e.entry_time),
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


# ──────────────────────────────────────────────────────────────
# Main detection  (optimised)
# ──────────────────────────────────────────────────────────────

def detect_entries(
    trajectories,
    airspace: Airspace,
    sector_names: list[str] | None = None,
    minimum_time_seconds: float = 0,
    reentry_time_seconds: float = 0,
) -> list[Entry]:

    # ── 1. Candidate sector names ─────────────────────────────
    #    Default: only sectors referenced by at least one
    #    configuration (others can never be "active").
    if sector_names is None:
        candidate_names: set[str] = set()
        for config in airspace.configurations.values():
            candidate_names.update(config.sector_names)
    else:
        candidate_names = set(sector_names)

    # ── 2. Prepare sectors (Shapely polygons + prepared) ──────
    prepared_sectors: dict[str, _PreparedSector] = {}
    for name in candidate_names:
        sector = airspace.operational_sector(name)
        if sector is not None:
            prepared_sectors[name] = _PreparedSector(sector)

    # ── 3. STRtree spatial index on every volume polygon ──────
    #    Allows O(log V) lookup per segment instead of O(V).
    all_polygons: list = []
    volume_info: list[tuple[str, int]] = []  # (sector_name, vol_idx)

    for name, psector in prepared_sectors.items():
        for i, pvol in enumerate(psector.volumes):
            all_polygons.append(pvol.volume.polygon)
            volume_info.append((name, i))

    tree = STRtree(all_polygons) if all_polygons else None

    # ── 4. Pre-compute opening-period data ────────────────────
    #    Avoids calling airspace.active_sector_names() which
    #    builds full OperationalSector objects every time.
    _PeriodInfo = tuple[datetime, datetime, frozenset[str]]
    period_data: list[_PeriodInfo] = []

    for period in airspace.opening_periods:
        start_dt = datetime.combine(period.day, period.start_time)
        end_dt = (
            datetime.combine(period.day, period.end_time)
            + timedelta(minutes=1)
        )
        if end_dt <= start_dt:
            end_dt += timedelta(days=1)

        cfg_key = (period.acc_name, period.configuration_name)
        config = airspace.configurations.get(cfg_key)
        if config is None:
            continue

        names = frozenset(
            n for n in config.sector_names if n in prepared_sectors
        )
        if names:
            period_data.append((start_dt, end_dt, names))

    active_cache: dict[int, frozenset[str]] = {}

    def active_at(moment: datetime) -> frozenset[str]:
        key = int(moment.replace(microsecond=0).timestamp())
        if key not in active_cache:
            names: set[str] = set()
            for p_start, p_end, p_names in period_data:
                if p_start <= moment < p_end:
                    names |= p_names
            active_cache[key] = frozenset(names)
        return active_cache[key]

    # ── 5. Process trajectories ───────────────────────────────
    entries: list[Entry] = []

    for trajectory in trajectories:
        for segment in trajectory.segments:
            seg_start = datetime.combine(
                segment.date_begin, segment.time_begin,
            )
            seg_end = datetime.combine(
                segment.date_end, segment.time_end,
            )
            seg_mid = seg_start + (seg_end - seg_start) / 2

            # Active sectors at start / middle / end of segment
            active_names = (
                active_at(seg_start)
                | active_at(seg_mid)
                | active_at(seg_end)
            )
            if not active_names:
                continue

            # Build LineString ONCE per segment
            line = LineString([
                (segment.lon_begin, segment.lat_begin),
                (segment.lon_end, segment.lat_end),
            ])
            if line.length == 0:
                continue

            # ── Spatial filter via STRtree ────────────────────
            if tree is not None:
                candidate_indices = tree.query(line)
            else:
                candidate_indices = []

            # Group candidate volumes by sector (active only)
            sector_vols: dict[str, list[_PreparedVolume]] = defaultdict(list)
            for idx in candidate_indices:
                sname, vidx = volume_info[int(idx)]
                if sname in active_names:
                    sector_vols[sname].append(
                        prepared_sectors[sname].volumes[vidx],
                    )

            # ── Intersect each candidate sector ───────────────
            for sector_name, cand_volumes in sector_vols.items():
                intervals = _volumes_intervals(
                    line,
                    segment.fl_begin,
                    segment.fl_end,
                    cand_volumes,
                )
                if not intervals:
                    continue

                for u_entry, u_exit in intervals:
                    entry_time = _segment_time(segment, u_entry)
                    exit_time = _segment_time(segment, u_exit)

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

    entries = _merge_entries(entries, reentry_time_seconds)

    return [
        entry
        for entry in entries
        if entry.duration_seconds >= minimum_time_seconds
    ]
