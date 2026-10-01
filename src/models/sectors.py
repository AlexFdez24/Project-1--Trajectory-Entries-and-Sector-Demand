from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from src.models.inputData import AirspacePoint

# ---------------------------------------------------------------------------
# Volume  (airblock + vertical band)
# ---------------------------------------------------------------------------

@dataclass
class Volume:
    airblock_name: str
    bottom_level: float
    top_level: float
    points: list[AirspacePoint] = field(default_factory=list)
    _polygon: Polygon | None = field(default=None, init=False, repr=False, compare=False)

    # ------------------------------------------------------------------
    # Vertical containment
    # ------------------------------------------------------------------

    def contains_level(self, flight_level: float) -> bool:
        return self.bottom_level <= flight_level < self.top_level

    def overlaps_levels(self, lower: float, upper: float) -> bool:
        if lower > upper:
            lower, upper = upper, lower
        return lower < self.top_level and upper >= self.bottom_level

    # ------------------------------------------------------------------
    # Horizontal footprint
    # ------------------------------------------------------------------

    @property
    def polygon(self) -> Polygon:
        if self._polygon is None:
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
    name: str
    volumes: list[Volume] = field(default_factory=list)

    @property
    def bottom_level(self) -> float:
        return min(v.bottom_level for v in self.volumes)

    @property
    def top_level(self) -> float:
        return max(v.top_level for v in self.volumes)


# ---------------------------------------------------------------------------
# Collapsed Sector  (SPC)
# ---------------------------------------------------------------------------

@dataclass
class CollapsedSector:
    name: str
    airspace_type: str
    member_names: list[str] = field(default_factory=list)
    description: str = ""


# ---------------------------------------------------------------------------
# Operational Sector  (resolved, ready for geometry queries)
# ---------------------------------------------------------------------------

@dataclass
class OperationalSector:
    name: str
    volumes: list[Volume] = field(default_factory=list)
    is_collapsed: bool = False
    elementary_sector_names: list[str] = field(default_factory=list)

    _footprint: BaseGeometry | None = field(default=None, init=False, repr=False, compare=False)

    @property
    def footprint(self) -> BaseGeometry:
        if self._footprint is None:
            self._footprint = unary_union([volume.polygon for volume in self.volumes])
        return self._footprint


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

@dataclass
class Configuration:
    acc_name: str
    name: str
    sector_names: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Opening Period  (one COS record)
# ---------------------------------------------------------------------------

@dataclass
class OpeningPeriod:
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
        end = datetime.combine(self.day, self.end_time) + timedelta(minutes=1)
        if end <= self.start:
            end += timedelta(days=1)
        return end

    def contains(self, moment: datetime) -> bool:
        return self.start <= moment < self.end


# ---------------------------------------------------------------------------
# Airspace  (top-level container)
# ---------------------------------------------------------------------------

@dataclass
class Airspace:
    elementary_sectors: dict[str, ElementarySector] = field(default_factory=dict)
    collapsed_sectors: dict[str, CollapsedSector] = field(default_factory=dict)
    configurations: dict[tuple[str, str], Configuration] = field(default_factory=dict)
    opening_periods: list[OpeningPeriod] = field(default_factory=list)
    unresolved_names: list[str] = field(default_factory=list)

    # ------------------------------------------------------------------
    # Sector resolution
    # ------------------------------------------------------------------

    def elementary_sectors_of(self, name: str) -> list[ElementarySector]:
        return self._resolve_elementary(name, visited=set())

    def _resolve_elementary(self, name: str, visited: set[str]) -> list[ElementarySector]:
        if name in visited:
            raise ValueError(f"Circular airspace reference: {name}")

        if name in self.elementary_sectors:
            return [self.elementary_sectors[name]]
        
        collapsed = self.collapsed_sectors.get(name)
        if collapsed is None:
            return []

        visited = visited | {name}
        result: list[ElementarySector] = []
        for member_name in collapsed.member_names:
            result.extend(self._resolve_elementary(member_name, visited))
        return result

    def operational_sector(self, name: str) -> OperationalSector | None:
        elementary = self.elementary_sectors_of(name)
        if not elementary:
            return None

        volumes: list[Volume] = []
        es_names: list[str] = []
        
        for es in elementary:
            if es.name not in es_names:
                es_names.append(es.name)
            volumes.extend(es.volumes)

        return OperationalSector(
            name=name,
            volumes=volumes,
            is_collapsed=name in self.collapsed_sectors,
            elementary_sector_names=es_names,
        )

    # ------------------------------------------------------------------
    # Configuration / opening-scheme queries
    # ------------------------------------------------------------------

    def active_configuration(self, acc_name: str, moment: datetime) -> Configuration | None:
        for period in self.opening_periods:
            if period.acc_name == acc_name and period.contains(moment):
                key = (acc_name, period.configuration_name)
                return self.configurations.get(key)
        return None

    def active_sectors(self, moment: datetime, acc_name: str | None = None) -> list[OperationalSector]:
        result: list[OperationalSector] = []
        seen: set[str] = set()

        for period in self.opening_periods:
            if not period.contains(moment):
                continue

            if acc_name is not None and period.acc_name != acc_name:
                continue

            key = (period.acc_name, period.configuration_name)
            config = self.configurations.get(key)
            if config is None:
                continue

            for sector_name in config.sector_names:
                if sector_name in seen:
                    continue

                op = self.operational_sector(sector_name)
                if op is not None:
                    result.append(op)
                    seen.add(sector_name)
        return result

    def active_sector_names(self, moment: datetime, acc_name: str | None = None) -> list[str]:
        return [sector.name for sector in self.active_sectors(moment, acc_name)]

        def active_sector_names(
        self,
        moment: datetime,
        acc_name: str | None = None,
        ) -> list[str]:
            return [
                sector.name
                for sector in self.active_sectors(moment, acc_name)
            ]

    def active_intervals_for_sector(
        self,
        sector_name: str,
        acc_name: str | None = None,
    ) -> list[tuple[datetime, datetime]]:
        intervals = []

        for period in self.opening_periods:
            if acc_name is not None and period.acc_name != acc_name:
                continue

            config = self.configurations.get(
                (period.acc_name, period.configuration_name)
            )

            if config is None:
                continue

            if sector_name not in config.sector_names:
                continue

            intervals.append(
                (period.start, period.end)
            )

        intervals.sort(
            key=lambda interval: interval[0]
        )

        if not intervals:
            return []

        merged = [intervals[0]]

        for start, end in intervals[1:]:
            previous_start, previous_end = merged[-1]

            if start <= previous_end:
                merged[-1] = (
                    previous_start,
                    max(previous_end, end),
                )
            else:
                merged.append(
                    (start, end)
                )

        return merged

    def active_sector_names_between(
        self,
        start: datetime,
        end: datetime,
        acc_name: str | None = None,
    ) -> list[str]:
        if end < start:
            start, end = end, start

        if start == end:
            return self.active_sector_names(
                start,
                acc_name,
            )

        names = set()

        for period in self.opening_periods:
            if acc_name is not None and period.acc_name != acc_name:
                continue

            if period.end <= start or period.start >= end:
                continue

            config = self.configurations.get(
                (period.acc_name, period.configuration_name)
            )

            if config is None:
                continue

            names.update(
                config.sector_names
            )

        return sorted(names)