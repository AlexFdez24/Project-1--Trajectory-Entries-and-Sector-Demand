from pathlib import Path

from src.models.inputData import Airblock, AirspacePoint

# =================================================================================================================
# Function: parse_are
# Description: Parses ARE (Airblocks) data files, extracting 15-field header records and their associated boundary 
#              coordinate points to construct Airblock objects with metrics and vertical limits.
#
# Inputs:
#   file_path : Path to the target ARE file [str | Path].
#
# Outputs:
#   list      : List of parsed airblock objects containing spatial points and metrics [list[Airblock]].
# =================================================================================================================
def parse_are(file_path: str | Path) -> list[Airblock]:
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    with file_path.open("r", encoding="utf-8", errors="replace") as file:
        lines = [
            (line_number, line.strip())
            for line_number, line in enumerate(file, start=1)
            if line.strip()
        ]

    airblocks = []
    i = 0

    while i < len(lines):
        line_number, line = lines[i]
        fields = line.split()

        if len(fields) != 15:
            raise ValueError(
                f"Invalid ARE header at line {line_number}. "
                f"Expected 15 fields, found {len(fields)}."
            )

        try:
            number_of_points = int(fields[0])

            label_latitude = float(fields[1])
            label_longitude = float(fields[2])

            flights = float(fields[3])

            bottom_level = float(fields[4])
            top_level = float(fields[5])

            surface = float(fields[6])
            sector_num = float(fields[7])
            flight_time = float(fields[8])
            traffic_density = float(fields[9])

            x_mileage = float(fields[10])
            route_extension = float(fields[11])

            value_1 = float(fields[12])
            value_2 = float(fields[13])

            name = fields[14]

        except ValueError as error:
            raise ValueError(
                f"Invalid ARE data at line {line_number}: {line}"
            ) from error

        i += 1
        points = []

        for _ in range(number_of_points):
            if i >= len(lines):
                raise ValueError(
                    f"Unexpected end of ARE file while reading "
                    f"airblock '{name}'"
                )

            point_line_number, point_line = lines[i]
            point_fields = point_line.split()

            if len(point_fields) != 2:
                raise ValueError(
                    f"Invalid ARE point at line "
                    f"{point_line_number}: {point_line}"
                )

            try:
                latitude = float(point_fields[0])
                longitude = float(point_fields[1])

            except ValueError as error:
                raise ValueError(
                    f"Invalid ARE coordinates at line "
                    f"{point_line_number}: {point_line}"
                ) from error

            points.append(
                AirspacePoint(
                    latitude=latitude,
                    longitude=longitude,
                )
            )

            i += 1

        airblocks.append(
            Airblock(
                number_of_points=number_of_points,
                label_latitude=label_latitude,
                label_longitude=label_longitude,
                flights=flights,
                bottom_level=bottom_level,
                top_level=top_level,
                surface=surface,
                sector_num=sector_num,
                flight_time=flight_time,
                traffic_density=traffic_density,
                x_mileage=x_mileage,
                route_extension=route_extension,
                value_1=value_1,
                value_2=value_2,
                name=name,
                points=points,
            )
        )

    return airblocks