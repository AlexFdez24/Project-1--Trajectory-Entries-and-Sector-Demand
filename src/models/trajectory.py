from dataclasses import dataclass, field
from datetime import date, time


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

    segment_length: float | None = None
    segment_parity_colour: int | None = None


@dataclass
class Trajectory:
    flight_identifier: int
    segments: list[TrajectorySegment] = field(default_factory=list)