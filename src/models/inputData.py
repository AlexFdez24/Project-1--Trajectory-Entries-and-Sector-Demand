from dataclasses import dataclass, field
from datetime import date, time

# ==============================================================================================
# Class: FileHeader
# Description: Standard header for SPC, CFG, and COS files.
#
# Attributes:
#   marker            : File header identifier [str].
#   file_type         : Format type of the file [str].
#   version           : Format version number [int].
#   airac_cycle       : Identifier for the AIRAC cycle [int].
#   airac_start_date  : Start date of the AIRAC cycle [date].
#   airac_end_date    : End date of the AIRAC cycle [date].
#   number_of_records : Record count contained in the file [int].
#   datasource        : Source of the data [str].
# ==============================================================================================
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


# ---------------------------------------------------------------------------
# ARE - Airblocks
# ---------------------------------------------------------------------------
# ==============================================================================================
# Class: AirspacePoint
# Description: Defines a geographical coordinate point (latitude/longitude).
#
# Attributes:
#   latitude  : Geographical latitude coordinate in degrees [float].
#   longitude : Geographical longitude coordinate in degrees [float].
# ==============================================================================================
@dataclass
class AirspacePoint:
    latitude: float
    longitude: float

# ==============================================================================================
# Class: Airblock
# Description: Defines a 3D airspace block, including geographical bounds, vertical limits, 
#              metrics, and boundary coordinates.
#
# Attributes:
#   number_of_points : Total count of boundary points defining the block [int].
#   label_latitude   : Latitude coordinate for displaying the label [float].
#   label_longitude  : Longitude coordinate for displaying the label [float].
#   flights          : Flight count [float].
#   bottom_level     : Lower altitude flight level [float].
#   top_level        : Upper altitude flight level [float].
#   surface          : Total surface area of the airblock [float].
#   sector_num       : Sector numerical ID [float].
#   flight_time      : Total flight time within the block [float].
#   traffic_density  : Calculated traffic density [float].
#   x_mileage        : Total distance inside the block [float].
#   route_extension  : Route extension or delay factor [float].
#   value_1          : Domain-specific parameter 1 [float].
#   value_2          : Domain-specific parameter 2 [float].
#   name             : Name of the airblock [str].
#   points           : List of boundary points defining the perimeter [list[AirspacePoint]].
# ==============================================================================================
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


# ---------------------------------------------------------------------------
# SLS - Elementary sectors
# ---------------------------------------------------------------------------
# ==============================================================================================
# Class: SectorListRecord
# Description: Mapping record connecting an elementary sector to a 3D airspace volume.
#
# Attributes:
#   sector_name          : Name of the elementary sector [str].
#   volume_sign          : Sign indicator for the volume [str].
#   volume_name          : Name of the associated airspace volume [str].
#   volume_bottom_level  : Minimum flight level of the volume [float].
#   volume_top_level     : Maximum flight level of the volume [float].
# ==============================================================================================
@dataclass
class SectorListRecord:
    sector_name: str
    volume_sign: str
    volume_name: str
    volume_bottom_level: float
    volume_top_level: float


# ---------------------------------------------------------------------------
# SPC - Airspace / collapsed sectors
# ---------------------------------------------------------------------------
# ==============================================================================================
# Class: SubAirspace
# Description: Represents a component sector or element within a larger airspace structure.
#
# Attributes:
#   marker        : Marker tag [str].
#   name          : Name of the sub-airspace element [str].
#   airspace_type : Type of the sub-airspace [str].
# ==============================================================================================
@dataclass
class SubAirspace:
    marker: str
    name: str
    airspace_type: str

# ==============================================================================================
# Class: SpcAirspace
# Description: Represents a collapsed airspace structure.
#
# Attributes:
#   marker                  : Airspace section marker tag [str].
#   airspace_id             : Identifier for the airspace [str].
#   name                    : Name of the collapsed airspace [str].
#   airspace_type           : Type of the airspace [str].
#   number_of_sub_airspaces : Count of sub-airspaces [int].
#   category                : Optional classification category [str | None].
#   sub_airspaces           : List of contained SubAirspace structures [list[SubAirspace]].
# ==============================================================================================
@dataclass
class SpcAirspace:
    marker: str
    airspace_id: str
    name: str
    airspace_type: str
    number_of_sub_airspaces: int
    category: str | None = None
    sub_airspaces: list[SubAirspace] = field(default_factory=list)

# ==============================================================================================
# Class: SpcFile
# Description: Container structure representing the full contents of an SPC file.
#
# Attributes:
#   header      : Shared header [FileHeader | None].
#   airac_cycle : AIRAC cycle reference code [int | None].
#   airspaces   : List of airspaces defined in the file [list[SpcAirspace]].
# ==============================================================================================
@dataclass
class SpcFile:
    header: FileHeader | None
    airac_cycle: int | None
    airspaces: list[SpcAirspace] = field(default_factory=list)


# ---------------------------------------------------------------------------
# CFG - Configurations
# ---------------------------------------------------------------------------
# ==============================================================================================
# Class: ConfigurationRecord
# Description: Defines a sector assignment within a specific ACC configuration.
#
# Attributes:
#   acc_name           : Name of the Area Control Center (ACC) [str].
#   configuration_name : Name of the sector configuration scheme [str].
#   sector_name        : Name of the sector [str].
# ==============================================================================================
@dataclass
class ConfigurationRecord:
    acc_name: str
    configuration_name: str
    sector_name: str

# ==============================================================================================
# Class: ConfigurationFile
# Description: Container structure representing the full contents of a CFG file.
#
# Attributes:
#   header  : Shared header [FileHeader].
#   records : List of configuration records [list[ConfigurationRecord]].
# ==============================================================================================
@dataclass
class ConfigurationFile:
    header: FileHeader
    records: list[ConfigurationRecord] = field(default_factory=list)


# ---------------------------------------------------------------------------
# COS - Opening scheme
# ---------------------------------------------------------------------------
# ==============================================================================================
# Class: OpeningSchemeRecord
# Description: Schedule entry defining an operational sector configuration for a 
#              specific ACC during a time interval.
#
# Attributes:
#   date               : Operational date [date].
#   acc_name           : Name of the Area Control Center (ACC) [str].
#   start_time         : Start time of the configuration [time].
#   end_time           : End time of the configuration [time].
#   configuration_name : Name of the configuration applied [str].
#   origin             : Data source [str].
# ==============================================================================================
@dataclass
class OpeningSchemeRecord:
    date: date
    acc_name: str
    start_time: time
    end_time: time
    configuration_name: str
    origin: str

# ==============================================================================================
# Class: OpeningSchemeFile
# Description: Container structure representing the full contents of a COS file.
#
# Attributes:
#   header  : Shared header [FileHeader | None].
#   records : List of opening schedule entries [list[OpeningSchemeRecord]].
# ==============================================================================================
@dataclass
class OpeningSchemeFile:
    header: FileHeader | None
    records: list[OpeningSchemeRecord] = field(default_factory=list)