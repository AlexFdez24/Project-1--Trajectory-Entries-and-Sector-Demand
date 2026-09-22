from datetime import datetime
from pathlib import Path

from src.models.trajectory import (Trajectory, TrajectorySegment)

def parse_so6_segments(file_path: str | Path) -> list[TrajectorySegment]:
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    segments = []

    with file_path.open("r", encoding="utf-8", errors="replace") as file:

        for line_number, line in enumerate(file, start=1):

            line = line.strip()

            if not line:
                continue

            fields = line.split()

            if len(fields) != 20:
                raise ValueError(
                    f"Invalid SO6 record at line {line_number}. "
                    f"Expected 20 fields, found {len(fields)}."
                )

            try:
                segment = TrajectorySegment(
                    segment_identifier=fields[0],
                    origin=fields[1],
                    destination=fields[2],
                    aircraft_type=fields[3],
                    time_begin=datetime.strptime(fields[4], "%H%M%S").time(),
                    time_end=datetime.strptime(fields[5], "%H%M%S").time(),
                    fl_begin=int(fields[6]),
                    fl_end=int(fields[7]),
                    status=int(fields[8]),
                    call_sign=fields[9],
                    date_begin=datetime.strptime(fields[10], "%y%m%d").date(),
                    date_end=datetime.strptime(fields[11], "%y%m%d").date(),
                    lat_begin=float(fields[12]),
                    lon_begin=float(fields[13]),
                    lat_end=float(fields[14]),
                    lon_end=float(fields[15]),
                    flight_identifier=int(fields[16]),
                    sequence=int(fields[17]),
                    segment_length=float(fields[18]),
                    segment_parity_colour=int(fields[19]),
                )

            except ValueError as error:
                raise ValueError(
                    f"Invalid SO6 data at line "
                    f"{line_number}: {line}"
                ) from error

            segments.append(segment)

    return segments


def parse_so6(file_path: str | Path) -> list[Trajectory]:
    segments = parse_so6_segments(file_path)

    trajectories_by_id = {}

    for segment in segments:

        flight_id = segment.flight_identifier

        if flight_id not in trajectories_by_id:
            trajectories_by_id[flight_id] = Trajectory(flight_identifier=flight_id)

        trajectories_by_id[flight_id].segments.append(segment)

    trajectories = list(trajectories_by_id.values())

    for trajectory in trajectories:
        trajectory.segments.sort(
            key=lambda segment: segment.sequence
        )

    return trajectories