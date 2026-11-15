from dataclasses import dataclass, field
from datetime import date, time

# ==============================================================================================
# Class: TrajectorySegment
# Description: Represents a discrete 4D navigational leg within a flight path, including 
#              time, spatial coordinates, and altitude.
#
# Attributes:
#   segment_identifier    : Identifier for the trajectory segment [str].
#   origin                : Departure aerodrome or waypoint identifier [str].
#   destination           : Arrival aerodrome or waypoint identifier [str].
#   aircraft_type         : ICAO aircraft type designator [str].
#   time_begin            : Start time of the segment [time].
#   time_end              : End time of the segment [time].
#   fl_begin              : Flight level at segment start [float].
#   fl_end                : Flight level at segment end [float].
#   status                : Operational status [int].
#   call_sign             : Radiotelephony flight identifier [str].
#   date_begin            : Date at segment start [date].
#   date_end              : Date at segment end [date].
#   lat_begin             : Starting latitude coordinate in degrees [float].
#   lon_begin             : Starting longitude coordinate in degrees [float].
#   lat_end               : Ending latitude coordinate in degrees [float].
#   lon_end               : Ending longitude coordinate in degrees [float].
#   flight_identifier     : Numerical ID of the flight [int].
#   sequence              : Sequential index of the segment in the full trajectory [int].
#   segment_length        : Spatial length of the segment [float].
#   segment_parity_colour : Color code or parity indicator [int].
# ==============================================================================================
@dataclass
class TrajectorySegment:
    segment_identifier: str
    origin: str
    destination: str
    aircraft_type: str
    time_begin: time
    time_end: time
    fl_begin: float
    fl_end: float
    status: int
    call_sign: str
    date_begin: date
    date_end: date
    lat_begin: float
    lon_begin: float
    lat_end: float
    lon_end: float
    flight_identifier: int
    sequence: int
    segment_length: float
    segment_parity_colour: int

# ======================================================================================================
# Class: Trajectory
# Description: Represents a complete flight trajectory composed of sequential trajectory segments.
#
# Attributes:
#   flight_identifier : Numerical ID of the flight [int].
#   segments          : Ordered list of trajectory segments forming the path [list[TrajectorySegment]].
# ======================================================================================================
@dataclass
class Trajectory:
    flight_identifier: int
    segments: list[TrajectorySegment] = field(default_factory=list)