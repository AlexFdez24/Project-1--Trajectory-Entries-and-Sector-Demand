from dataclasses import dataclass, field
from datetime import date, time

from shapely.geometry import Polygon


@dataclass
class Airblock:
    name: str
    polygon: Polygon
    bottom_fl: float
    top_fl: float


@dataclass
class SectorAirblock:
    name: str
    bottom_fl: float
    top_fl: float


@dataclass
class ElementarySector:
    name: str
    airblocks: list[SectorAirblock] = field(default_factory=list)


@dataclass
class CollapsedSector:
    name: str
    members: list[str] = field(default_factory=list)


@dataclass
class Configuration:
    acc_name: str
    name: str
    sectors: list[str] = field(default_factory=list)


@dataclass
class OpeningPeriod:
    date: date
    acc_name: str
    start_time: time
    end_time: time
    configuration_name: str


@dataclass
class Airspace:
    airblocks: dict[str, Airblock] = field(default_factory=dict)

    elementary_sectors: dict[str, ElementarySector] = field(
        default_factory=dict
    )

    collapsed_sectors: dict[str, CollapsedSector] = field(
        default_factory=dict
    )

    configurations: dict[str, Configuration] = field(
        default_factory=dict
    )

    opening_scheme: list[OpeningPeriod] = field(
        default_factory=list
    )