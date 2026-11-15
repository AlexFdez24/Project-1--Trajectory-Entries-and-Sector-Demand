from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from src.models.inputData import AirspacePoint

# ==============================================================================================
# Class: Volume
# Description: Defines a 3D volume formed by a 2D airblock and vertical flight level boundaries.
#
# Attributes:
#   airblock_name   : Name of the airblock [str].
#   bottom_level    : Minimum flight level [float].
#   top_level       : Maximum flight level [float].
#   points          : Geographical boundary points defining the airspace [list[AirspacePoint]].
#
# Properties:
#   polygon         : Dynamically constructs the 2D Shapely airspace [Polygon].
#
# Methods:
#   contains_level  : Checks if a given flight level falls within the vertical bounds [bool].
#   overlaps_levels : Checks if a flight level interval overlaps with the volume limits [bool].
# ==============================================================================================
@dataclass
class Volume:
    airblock_name: str
    bottom_level: float
    top_level: float
    points: list[AirspacePoint] = field(default_factory=list)
    
    _polygon: Polygon | None = field(default=None, init=False, repr=False, compare=False)

    def contains_level(self, flight_level: float) -> bool:
        return self.bottom_level <= flight_level < self.top_level

    def overlaps_levels(self, lower: float, upper: float) -> bool:
        if lower > upper:
            lower, upper = upper, lower
        return lower < self.top_level and upper >= self.bottom_level

    @property
    def polygon(self) -> Polygon:
        if self._polygon is None:
            coords = [(p.longitude, p.latitude) for p in self.points]
            poly = Polygon(coords)
            if not poly.is_valid:
                poly = poly.buffer(0)
            self._polygon = poly
        return self._polygon

# ==============================================================================================
# Class: ElementarySector
# Description: Basic sector unit composed of one or more 3D volumes.
#
# Attributes:
#   name    : Name of the elementary sector [str].
#   volumes : List of 3D volumes [list[Volume]].
#
# Properties:
#   bottom_level : Minimum flight level across all volumes [float].
#   top_level    : Maximum flight level across all volumes [float].
# ==============================================================================================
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

# ==============================================================================================
# Class: CollapsedSector
# Description: Defines a composite sector formed by grouping multiple elementary sectors.
#
# Attributes:
#   name          : Name of the collapsed sector [str].
#   airspace_type : Type of the collapsed airspace [str].
#   member_names  : Identifiers of constituent elementary sectors [list[str]].
#   description   : Additional description [str].
# ==============================================================================================
@dataclass
class CollapsedSector:
    name: str
    airspace_type: str
    member_names: list[str] = field(default_factory=list)
    description: str = ""

# ===================================================================================================================
# Class: OperationalSector
# Description: Sector ready for geometric analysis, combining constituent volumes and calculating merged footprints.
#
# Attributes:
#   name                    : Name of the operational sector [str].
#   volumes                 : Combined list of 3D volumes forming the sector [list[Volume]].
#   is_collapsed            : Flag indicating if the sector is a collapsed structure [bool].
#   elementary_sector_names : Names of elementary sectors comprising this unit [list[str]].
#
# Properties:
#   footprint               : 2D Shapely geometry formed by combining volume polygons [BaseGeometry].
# ===================================================================================================================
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

# ==============================================================================================
# Class: Configuration
# Description: Maps an active group of sectors assigned to an Area Control Center (ACC).
#
# Attributes:
#   acc_name     : Name of the Area Control Center [str].
#   name         : Name of the configuration scheme [str].
#   sector_names : List of active sector names under this configuration [list[str]].
# ==============================================================================================
@dataclass
class Configuration:
    acc_name: str
    name: str
    sector_names: list[str] = field(default_factory=list)

# ========================================================================================================
# Class: OpeningPeriod
# Description: Operational time window during which a specific sector configuration is active for an ACC.
#
# Attributes:
#   day                : Date of operation [date].
#   acc_name           : Name of the Area Control Center [str].
#   configuration_name : Name of the active sector configuration [str].
#   start_time         : Interval start time [time].
#   end_time           : Interval end time [time].
#   origin             : Data source [str].
#
# Properties:
#   start              : Derived starting datetime [datetime].
#   end                : Derived ending datetime, accounting for overnight spans [datetime].
#
# Methods:
#   contains           : Checks if a specific datetime falls within the opening period [bool].
# ========================================================================================================
@dataclass
class OpeningPeriod:
    day: date
    acc_name: str
    configuration_name: str
    start_time: time
    end_time: time
    origin: str = ""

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

# ==================================================================================================================================
# Class: Airspace
# Description: High-level container and query engine for all airspace structures, managing sector resolutions, configurations, 
#              and time-based active sector lookups.
#
# Attributes:
#   elementary_sectors           : Lookup table mapping names to ElementarySector instances [dict[str, ElementarySector]].
#   collapsed_sectors            : Lookup table mapping names to CollapsedSector instances [dict[str, CollapsedSector]].
#   configurations               : Lookup table mapping (ACC, config_name) to Configuration [dict[tuple[str, str], Configuration]].
#   opening_periods              : Chronological list of opening schedule records [list[OpeningPeriod]].
#   unresolved_names             : Unresolved sector identifiers requiring post-processing [list[str]].
#
# Methods:
#   elementary_sectors_of        : Resolves a sector name into its underlying elementary sectors [list[ElementarySector]].
#   operational_sector           : Builds an OperationalSector instance for geometry queries [OperationalSector | None].
#   active_configuration         : Retrieves the active configuration for an ACC at a specific moment [Configuration | None].
#   active_sectors               : Returns active OperationalSector instances at a given moment [list[OperationalSector]].
#   active_sector_names          : Returns names of active sectors at a given moment [list[str]].
#   active_intervals_for_sector  : Calculates and merges active time intervals for a sector [list[tuple[datetime, datetime]]].
#   active_sector_names_between  : Returns unique active sector names within a time window [list[str]].
# ==================================================================================================================================
@dataclass
class Airspace:
    elementary_sectors: dict[str, ElementarySector] = field(default_factory=dict)
    collapsed_sectors: dict[str, CollapsedSector] = field(default_factory=dict)
    configurations: dict[tuple[str, str], Configuration] = field(default_factory=dict)
    opening_periods: list[OpeningPeriod] = field(default_factory=list)
    unresolved_names: list[str] = field(default_factory=list)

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