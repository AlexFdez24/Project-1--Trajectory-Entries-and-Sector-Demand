from datetime import date, time
from pathlib import Path
from typing import Iterator

from src.models.trajectory import Trajectory, TrajectorySegment

# ========================================================================================================
# Function: _parse_time
# Description: Converts a 6-character string representation of time (HHMMSS) into a datetime.time object.
#
# Inputs:
#   value : Time in HHMMSS format [str].
#
# Outputs:
#   time  : Parsed time [time].
# ========================================================================================================
def _parse_time(value: str) -> time:
    return time(
        int(value[0:2]),
        int(value[2:4]),
        int(value[4:6]),
    )

# ==========================================================================================================
# Function: _parse_date
# Description: Converts a 6-character string representation of a date (YYMMDD) into a datetime.date object, 
#              handling two-digit year expansion.
#
# Inputs:
#   value : Date in YYMMDD format [str].
#
# Outputs:
#   date  : Parsed date [date].
# ==========================================================================================================
def _parse_date(value: str) -> date:
    year = int(value[0:2])
    year += 2000 if year <= 68 else 1900

    return date(
        year,
        int(value[2:4]),
        int(value[4:6]),
    )

# ==============================================================================================
# Function: _iter_so6_segments
# Description: Reads an SO6 flight data file (Trajectories), parsing 20-field records into 
#              TrajectorySegment instances with internal string caching.
#
# Inputs:
#   file_path : Path to the target SO6 file [str | Path].
#
# Outputs:
#   Iterator  : Generator yielding parsed trajectory segments [Iterator[TrajectorySegment]].
# ==============================================================================================
def _iter_so6_segments(file_path: str | Path) -> Iterator[TrajectorySegment]:
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    time_cache: dict[str, time] = {}
    date_cache: dict[str, date] = {}

    with file_path.open("r", encoding="utf-8", errors="replace") as file:
        for line_number, line in enumerate(file, start=1):
            fields = line.split()

            if not fields:
                continue

            if len(fields) != 20:
                raise ValueError(
                    f"Invalid SO6 record at line {line_number}. "
                    f"Expected 20 fields, found {len(fields)}."
                )

            try:
                time_begin_value = fields[4]
                time_end_value = fields[5]
                date_begin_value = fields[10]
                date_end_value = fields[11]

                time_begin = time_cache.get(time_begin_value)
                if time_begin is None:
                    time_begin = _parse_time(time_begin_value)
                    time_cache[time_begin_value] = time_begin

                time_end = time_cache.get(time_end_value)
                if time_end is None:
                    time_end = _parse_time(time_end_value)
                    time_cache[time_end_value] = time_end

                date_begin = date_cache.get(date_begin_value)
                if date_begin is None:
                    date_begin = _parse_date(date_begin_value)
                    date_cache[date_begin_value] = date_begin

                date_end = date_cache.get(date_end_value)
                if date_end is None:
                    date_end = _parse_date(date_end_value)
                    date_cache[date_end_value] = date_end

                yield TrajectorySegment(
                    segment_identifier=fields[0],
                    origin=fields[1],
                    destination=fields[2],
                    aircraft_type=fields[3],
                    time_begin=time_begin,
                    time_end=time_end,
                    fl_begin=int(fields[6]),
                    fl_end=int(fields[7]),
                    status=int(fields[8]),
                    call_sign=fields[9],
                    date_begin=date_begin,
                    date_end=date_end,
                    lat_begin=float(fields[12]),
                    lon_begin=float(fields[13]),
                    lat_end=float(fields[14]),
                    lon_end=float(fields[15]),
                    flight_identifier=int(fields[16]),
                    sequence=int(fields[17]),
                    segment_length=float(fields[18]),
                    segment_parity_colour=int(fields[19]),
                )
            except (ValueError, IndexError) as error:
                raise ValueError(
                    f"Invalid SO6 data at line {line_number}: {line.rstrip()}"
                ) from error

# ==============================================================================================
# Function: parse_so6_segments
# Description: Reads an SO6 file (Trajectories) and returns a complete list of all 
#              individual trajectory segments across all flights.
#
# Inputs:
#   file_path : Path to the target SO6 file [str | Path].
#
# Outputs:
#   list      : List of parsed trajectory segments [list[TrajectorySegment]].
# ==============================================================================================
def parse_so6_segments(file_path: str | Path) -> list[TrajectorySegment]:
    return list(_iter_so6_segments(file_path))

# ===================================================================================================
# Function: parse_so6
# Description: Reads an SO6 file (Trajectories), groups trajectory segments by flight identifier,
#              sorts each flight's segments by sequence number, and returns full Trajectory objects.
#
# Inputs:
#   file_path : Path to the target SO6 file [str | Path].
#
# Outputs:
#   list      : List of Trajectory instances containing sorted flight segments [list[Trajectory]].
# ===================================================================================================
def parse_so6(file_path: str | Path) -> list[Trajectory]:
    trajectories_by_id: dict[int, Trajectory] = {}

    for segment in _iter_so6_segments(file_path):
        flight_id = segment.flight_identifier
        trajectory = trajectories_by_id.get(flight_id)

        if trajectory is None:
            trajectory = Trajectory(flight_identifier=flight_id)
            trajectories_by_id[flight_id] = trajectory

        trajectory.segments.append(segment)

    trajectories = list(trajectories_by_id.values())

    for trajectory in trajectories:
        trajectory.segments.sort(key=lambda segment: segment.sequence)

    return trajectories