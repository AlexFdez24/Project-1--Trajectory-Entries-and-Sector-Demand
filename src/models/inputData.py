from dataclasses import dataclass, field
from datetime import date, time


# ---------------------------------------------------------
# Common header used by SPC, CFG and COS files
# ---------------------------------------------------------

@dataclass
class FileHeader:
    marker: str
    file_type: str
    version: int
    airac_cycle: int
    airac_start_date: date
    airac_end_date: date
    number_of_records: int
    datasource: str


# ---------------------------------------------------------
# ARE - Airblocks
# ---------------------------------------------------------

@dataclass
class AirspacePoint:
    latitude: float
    longitude: float


@dataclass
class Airblock:
    number_of_points: int

    label_latitude: float
    label_longitude: float

    flights: float

    bottom_level: float
    top_level: float

    surface: float
    sector_num: float
    flight_time: float
    traffic_density: float

    x_mileage: float
    route_extension: float

    value_1: float
    value_2: float

    name: str

    points: list[AirspacePoint] = field(default_factory=list)


# ---------------------------------------------------------
# SLS - Elementary sectors
# ---------------------------------------------------------

@dataclass
class SectorListRecord:
    sector_name: str
    volume_sign: str
    volume_name: str
    volume_bottom_level: float
    volume_top_level: float


# ---------------------------------------------------------
# SPC - Airspace / collapsed sectors
# ---------------------------------------------------------

@dataclass
class SubAirspace:
    marker: str
    name: str
    airspace_type: str


@dataclass
class SpcAirspace:
    marker: str
    airspace_id: str
    name: str
    airspace_type: str
    number_of_sub_airspaces: int
    category: str | None = None

    sub_airspaces: list[SubAirspace] = field(default_factory=list)


@dataclass
class SpcFile:
    header: FileHeader | None
    airac_cycle: int | None
    airspaces: list[SpcAirspace] = field(default_factory=list)

    
# ---------------------------------------------------------
# CFG - Configurations
# ---------------------------------------------------------

@dataclass
class ConfigurationRecord:
    acc_name: str
    configuration_name: str
    sector_name: str


@dataclass
class ConfigurationFile:
    header: FileHeader
    records: list[ConfigurationRecord] = field(default_factory=list)


# ---------------------------------------------------------
# COS - Opening scheme
# ---------------------------------------------------------

@dataclass
class OpeningSchemeRecord:
    date: date
    acc_name: str

    start_time: time
    end_time: time

    configuration_name: str
    origin: str


@dataclass
class OpeningSchemeFile:
    header: FileHeader | None
    records: list[OpeningSchemeRecord] = field(default_factory=list)