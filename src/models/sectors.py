"""
Domain model for the linked airspace: Volume, ElementarySector,
CollapsedSector, OperationalSector, Configuration, OpeningPeriod
and the top-level Airspace container.

Coordinates follow the project convention (minutes of arc).
Flight levels are stored as floats (e.g. 245.0 for FL245).
Vertical containment uses half-open intervals [bottom, top).
Time containment uses half-open intervals [start, end).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from shapely.geometry import Polygon as ShapelyPolygon

from src.models.airspace import AirspacePoint


# ---------------------------------------------------------------------------
# Volume  (airblock + vertical band)
# ---------------------------------------------------------------------------

@dataclass
class Volume:
    """One airblock polygon restricted to a vertical band [bottom, top)."""

    airblock_name: str
    bottom_level: float
    top_level: float
    points: list[AirspacePoint] = field(default_factory=list)

    # Cached Shapely polygon (not included in equality / repr)
    _polygon: "ShapelyPolygon | None" = field(
        default=None, init=False, repr=False, compare=False
    )

    # ------------------------------------------------------------------
    # Vertical containment
    # ------------------------------------------------------------------

    def contains_level(self, flight_level: float) -> bool:
        """True when flight_level is inside [bottom_level, top_level)."""
        return self.bottom_level <= flight_level < self.top_level

    def overlaps_levels(self, lower: float, upper: float) -> bool:
        """True when the band [lower, upper] overlaps [bottom_level, top_level)."""
        if lower > upper:
            lower, upper = upper, lower
        return lower < self.top_level and upper >= self.bottom_level

    # ------------------------------------------------------------------
    # Horizontal footprint
    # ------------------------------------------------------------------

    @property
    def polygon(self) -> "ShapelyPolygon":
        """Lazy Shapely Polygon built from the airblock points.

        Coordinates are stored as (longitude, latitude) in minutes.
        An invalid polygon is auto-repaired with buffer(0).
        """
        if self._polygon is None:
            from shapely.geometry import Polygon

            coords = [(p.longitude, p.latitude) for p in self.points]
            poly = Polygon(coords)
            if not poly.is_valid:
                poly = poly.buffer(0)
            self._polygon = poly
        return self._polygon


# ---------------------------------------------------------------------------
# Elementary Sector
# ---------------------------------------------------------------------------

@dataclass
class ElementarySector:
    """A named elementary sector made of one or more Volumes."""

    name: str
    volumes: list[Volume] = field(default_factory=list)

    @property
    def bottom_level(self) -> float:
        """Lowest bottom level across all volumes."""
        return min(v.bottom_level for v in self.volumes)

    @property
    def top_level(self) -> float:
        """Highest top level across all volumes."""
        return max(v.top_level for v in self.volumes)


# ---------------------------------------------------------------------------
# Collapsed Sector  (SPC)
# ---------------------------------------------------------------------------

@dataclass
class CollapsedSector:
    """A collapsed/compound sector referencing elementary sector names."""

    name: str
    airspace_type: str          # e.g. "CS", "CRSA", "CLUS", "CRAS"
    member_names: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Operational Sector  (resolved, ready for geometry queries)
# ---------------------------------------------------------------------------

@dataclass
class OperationalSector:
    """A sector as it operates: flat list of volumes + merged footprint."""

    name: str
    volumes: list[Volume] = field(default_factory=list)
    is_collapsed: bool = False
    elementary_sector_names: list[str] = field(default_factory=list)

    _footprint: "object | None" = field(
        default=None, init=False, repr=False, compare=False
    )

    @property
    def footprint(self):
        """Lazy union of all volume polygons (Shapely geometry)."""
        if self._footprint is None:
            from shapely.ops import unary_union

            self._footprint = unary_union([v.polygon for v in self.volumes])
        return self._footprint

    @property
    def bottom_level(self) -> float:
        return min(v.bottom_level for v in self.volumes)

    @property
    def top_level(self) -> float:
        return max(v.top_level for v in self.volumes)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

@dataclass
class Configuration:
    """One CFG record: which sector names belong to a named configuration."""

    acc_name: str
    name: str
    sector_names: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Opening Period  (one COS record)
# ---------------------------------------------------------------------------

@dataclass
class OpeningPeriod:
    """One row from the opening-scheme file.

    The end_time in the raw COS file is *inclusive*, so internally we
    represent end as end_time + 1 minute (half-open interval [start, end)).
    If end <= start after the shift, we add one day (overnight period).
    """

    day: date
    acc_name: str
    configuration_name: str
    start_time: time
    end_time: time
    origin: str = ""

    # ------------------------------------------------------------------
    # Derived datetime helpers
    # ------------------------------------------------------------------

    @property
    def start(self) -> datetime:
        return datetime.combine(self.day, self.start_time)

    @property
    def end(self) -> datetime:
        """Internal end = raw end_time + 1 minute (half-open interval)."""
        end = datetime.combine(self.day, self.end_time) + timedelta(minutes=1)
        if end <= self.start:
            end += timedelta(days=1)
        return end

    def contains(self, moment: datetime) -> bool:
        """True when moment ∈ [start, end)."""
        return self.start <= moment < self.end


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class CircularAirspaceError(ValueError):
    """Raised when a collapsed sector references itself (directly or via chain)."""


# ---------------------------------------------------------------------------
# Airspace  (top-level container)
# ---------------------------------------------------------------------------

@dataclass
class Airspace:
    """Complete linked airspace model.

    Attributes
    ----------
    elementary_sectors : dict[str, ElementarySector]
        Keyed by sector name.
    collapsed_sectors : dict[str, CollapsedSector]
        Keyed by sector name.
    configurations : dict[tuple[str, str], Configuration]
        Keyed by (acc_name, config_name).
    opening_periods : list[OpeningPeriod]
        All COS rows.
    unresolved_names : list[str]
        Names referenced in SPC/CFG/COS that could not be resolved.
    """

    elementary_sectors: dict[str, ElementarySector] = field(default_factory=dict)
    collapsed_sectors: dict[str, CollapsedSector] = field(default_factory=dict)
    configurations: dict[tuple[str, str], Configuration] = field(default_factory=dict)
    opening_periods: list[OpeningPeriod] = field(default_factory=list)
    unresolved_names: list[str] = field(default_factory=list)

    # ------------------------------------------------------------------
    # Sector resolution
    # ------------------------------------------------------------------

    def elementary_sectors_of(self, name: str) -> list[ElementarySector]:
        """Return all elementary sectors that make up *name*.

        For an elementary sector, returns [that sector].
        For a collapsed sector, recursively expands member names.
        Raises CircularAirspaceError on cycles.
        """
        return self._resolve_elementary(name, visited=set())

    def _resolve_elementary(
        self, name: str, visited: set[str]
    ) -> list[ElementarySector]:
        if name in visited:
            raise CircularAirspaceError(
                f"Circular reference detected for airspace name: {name!r}"
            )
        if name in self.elementary_sectors:
            return [self.elementary_sectors[name]]
        if name in self.collapsed_sectors:
            visited = visited | {name}
            result: list[ElementarySector] = []
            for member in self.collapsed_sectors[name].member_names:
                result.extend(self._resolve_elementary(member, visited))
            return result
        return []

    def operational_sector(self, name: str) -> OperationalSector | None:
        """Build an OperationalSector for *name* (elementary or collapsed).

        Returns None when the name is unknown.
        """
        elementary = self.elementary_sectors_of(name)
        if not elementary:
            return None

        volumes: list[Volume] = []
        es_names: list[str] = []
        for es in elementary:
            if es.name not in es_names:
                es_names.append(es.name)
            volumes.extend(es.volumes)

        is_collapsed = name in self.collapsed_sectors
        return OperationalSector(
            name=name,
            volumes=volumes,
            is_collapsed=is_collapsed,
            elementary_sector_names=es_names,
        )

    # ------------------------------------------------------------------
    # Configuration / opening-scheme queries
    # ------------------------------------------------------------------

    def active_configuration(
        self, acc_name: str, moment: datetime
    ) -> Configuration | None:
        """Return the Configuration active for *acc_name* at *moment*, or None."""
        for period in self.opening_periods:
            if period.acc_name == acc_name and period.contains(moment):
                key = (acc_name, period.configuration_name)
                return self.configurations.get(key)
        return None

    def active_sectors(self, moment: datetime) -> list[OperationalSector]:
        """Return all OperationalSectors that are open at *moment*."""
        result: list[OperationalSector] = []
        seen: set[str] = set()
        for period in self.opening_periods:
            if not period.contains(moment):
                continue
            key = (period.acc_name, period.configuration_name)
            config = self.configurations.get(key)
            if config is None:
                continue
            for sector_name in config.sector_names:
                if sector_name in seen:
                    continue
                seen.add(sector_name)
                op = self.operational_sector(sector_name)
                if op is not None:
                    result.append(op)
        return result

    def active_sector_names(self, moment: datetime) -> list[str]:
        """Return the names of all sectors open at *moment*."""
        return [s.name for s in self.active_sectors(moment)]
