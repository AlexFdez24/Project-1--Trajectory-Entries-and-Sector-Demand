"""Detect trajectory entries into operational sectors.

An **entry** occurs when a flight transitions from outside a sector to inside
between the start and end of a trajectory segment.

A point is considered **inside** a sector when:
  - Its horizontal position (lon, lat in minutes of arc) is contained within
    at least one of the sector's volume polygons, AND
  - Its flight level is within that volume's vertical band [bottom, top).

Usage
-----
    from src.services.trajectory_entry_detector import detect_entries

    entries = detect_entries(trajectories, airspace)
    for e in entries:
        print(e.call_sign, e.sector_name, e.entry_time, e.entry_fl)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time

from shapely.geometry import Point

from src.models.sectors import Airspace, OperationalSector


# ---------------------------------------------------------------------------
# Result type
# ---------------------------------------------------------------------------

@dataclass
class TrajectoryEntry:
    """One detected entry of a flight into a sector."""

    flight_identifier: int
    call_sign: str
    sector_name: str
    entry_time: datetime   # approximate: start of the crossing segment
    entry_fl: int          # flight level at the start of the segment


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _combine(d: date, t: time) -> datetime:
    return datetime.combine(d, t)


def _inside(lon: float, lat: float, fl: float, sector: OperationalSector) -> bool:
    """True when (lon, lat, fl) is inside the operational sector.

    Checks each volume: the point must be horizontally inside the volume's
    polygon AND vertically inside its [bottom_level, top_level) band.
    """
    p = Point(lon, lat)
    for vol in sector.volumes:
        if vol.contains_level(fl) and vol.polygon.contains(p):
            return True
    return False


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def detect_entries(
    trajectories,
    airspace: Airspace,
    sector_names: list[str] | None = None,
) -> list[TrajectoryEntry]:
    """Detect all sector entries across a list of trajectories.

    Parameters
    ----------
    trajectories:
        List of Trajectory objects (from the SO6 parser).
    airspace:
        The fully built Airspace model.
    sector_names:
        If given, only check entries into these sector names.
        If None, check all sectors active at each moment.

    Returns
    -------
    list[TrajectoryEntry]
        One entry per (flight, sector, crossing segment).
    """
    # Pre-build OperationalSector objects to avoid rebuilding them repeatedly
    if sector_names is not None:
        candidate_names = set(sector_names)
    else:
        candidate_names = (
            set(airspace.elementary_sectors) | set(airspace.collapsed_sectors)
        )

    op_sectors: dict[str, OperationalSector] = {}
    for name in candidate_names:
        op = airspace.operational_sector(name)
        if op is not None:
            op_sectors[name] = op

    # Cache active sector names by minute to avoid scanning all periods repeatedly
    _active_cache: dict[datetime, list[str]] = {}

    def active_at(moment: datetime) -> list[str]:
        key = moment.replace(second=0, microsecond=0)
        if key not in _active_cache:
            names = airspace.active_sector_names(key)
            _active_cache[key] = [n for n in names if n in op_sectors]
        return _active_cache[key]

    entries: list[TrajectoryEntry] = []

    for traj in trajectories:
        for seg in traj.segments:
            t_begin = _combine(seg.date_begin, seg.time_begin)
            active = active_at(t_begin)

            for sector_name in active:
                sector = op_sectors[sector_name]

                inside_begin = _inside(
                    seg.lon_begin, seg.lat_begin, seg.fl_begin, sector
                )
                inside_end = _inside(
                    seg.lon_end, seg.lat_end, seg.fl_end, sector
                )

                # Entry: was outside at start, inside at end
                if not inside_begin and inside_end:
                    entries.append(
                        TrajectoryEntry(
                            flight_identifier=seg.flight_identifier,
                            call_sign=seg.call_sign,
                            sector_name=sector_name,
                            entry_time=t_begin,
                            entry_fl=seg.fl_begin,
                        )
                    )

    return entries
