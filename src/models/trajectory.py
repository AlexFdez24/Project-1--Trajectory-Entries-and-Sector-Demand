from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class TrajectorySegment:
    sequence: int

    start_time: datetime
    end_time: datetime

    start_latitude: float
    start_longitude: float
    start_fl: float

    end_latitude: float
    end_longitude: float
    end_fl: float


@dataclass
class Trajectory:
    flight_id: int
    callsign: str

    segments: list[TrajectorySegment] = field(
        default_factory=list
    )