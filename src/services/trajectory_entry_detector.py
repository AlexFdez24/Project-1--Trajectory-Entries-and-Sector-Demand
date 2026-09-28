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
from shapely.prepared import prep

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
# Prepared sector (optimised for repeated containment checks)
# ---------------------------------------------------------------------------

class _PreparedVolume:
    """A volume with a pre-computed prepared polygon for fast containment."""

    __slots__ = ("bottom", "top", "prepared", "bbox")

    def __init__(self, vol):
        self.bottom: float = vol.bottom_level
        self.top: float = vol.top_level
        poly = vol.polygon
        self.prepared = prep(poly)
        self.bbox = poly.bounds  # (minx, miny, maxx, maxy)


class _PreparedSector:
    """An operational sector with prepared volumes and a bounding box."""

    __slots__ = ("name", "volumes", "bbox")

    def __init__(self, op: OperationalSector):
        self.name = op.name
        self.volumes = [_PreparedVolume(v) for v in op.volumes]
        # Merge bounding boxes of all volumes
        if self.volumes:
            self.bbox = (
                min(v.bbox[0] for v in self.volumes),
                min(v.bbox[1] for v in self.volumes),
                max(v.bbox[2] for v in self.volumes),
                max(v.bbox[3] for v in self.volumes),
            )
        else:
            self.bbox = (0, 0, 0, 0)

    def contains(self, lon: float, lat: float, fl: float) -> bool:
        """Fast check: bounding box first, then prepared polygon + FL."""
        bx = self.bbox
        if lon < bx[0] or lon > bx[2] or lat < bx[1] or lat > bx[3]:
            return False
        p = Point(lon, lat)
        for vol in self.volumes:
            if vol.bottom <= fl < vol.top and vol.prepared.contains(p):
                return True
        return False


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _combine(d: date, t: time) -> datetime:
    return datetime.combine(d, t)


# Keep the old _inside function for the tests (they use OperationalSector)
def _inside(lon: float, lat: float, fl: float, sector: OperationalSector) -> bool:
    """True when (lon, lat, fl) is inside the operational sector."""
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
    # Pre-build and PREPARE all sectors (prepared polygons are ~10x faster)
    if sector_names is not None:
        candidate_names = set(sector_names)
    else:
        candidate_names = (
            set(airspace.elementary_sectors) | set(airspace.collapsed_sectors)
        )

    prep_sectors: dict[str, _PreparedSector] = {}
    for name in candidate_names:
        op = airspace.operational_sector(name)
        if op is not None:
            prep_sectors[name] = _PreparedSector(op)

    # Cache active sector names by minute
    _active_cache: dict[datetime, list[str]] = {}

    def active_at(moment: datetime) -> list[str]:
        key = moment.replace(second=0, microsecond=0)
        if key not in _active_cache:
            names = airspace.active_sector_names(key)
            _active_cache[key] = [n for n in names if n in prep_sectors]
        return _active_cache[key]

    entries: list[TrajectoryEntry] = []
    n_traj = len(trajectories)

    for i, traj in enumerate(trajectories):
        # Progress indicator every 500 trajectories
        if i % 500 == 0:
            print(f"  Procesando trayectoria {i}/{n_traj}...")

        for seg in traj.segments:
            t_begin = _combine(seg.date_begin, seg.time_begin)
            active = active_at(t_begin)

            for sector_name in active:
                sector = prep_sectors[sector_name]

                inside_begin = sector.contains(
                    seg.lon_begin, seg.lat_begin, seg.fl_begin
                )
                inside_end = sector.contains(
                    seg.lon_end, seg.lat_end, seg.fl_end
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
