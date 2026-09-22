from datetime import datetime
from pathlib import Path

from src.models.airspace import (
    FileHeader,
    SpcAirspace,
    SpcFile,
    SubAirspace,
)


def parse_spc(file_path: str | Path) -> SpcFile:
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    with file_path.open("r", encoding="utf-8", errors="replace") as file:
        lines = [
            (line_number, line.strip())
            for line_number, line in enumerate(file, start=1)
            if line.strip()
        ]

    if not lines:
        raise ValueError("Empty SPC file")

    # --------------------------------------------------
    # File header
    # --------------------------------------------------

    header_line_number, header_line = lines[0]
    fields = [field.strip() for field in header_line.split(";")]

    if len(fields) != 8:
        raise ValueError(
            f"Invalid SPC header at line {header_line_number}"
        )

    try:
        header = FileHeader(
            marker=fields[0],
            file_type=fields[1],
            version=int(fields[2]),
            airac_cycle=int(fields[3]),
            airac_start_date=datetime.strptime(
                fields[4],
                "%Y%m%d",
            ).date(),
            airac_end_date=datetime.strptime(
                fields[5],
                "%Y%m%d",
            ).date(),
            number_of_records=int(fields[6]),
            datasource=fields[7],
        )

    except ValueError as error:
        raise ValueError(
            f"Invalid SPC header: {header_line}"
        ) from error

    # --------------------------------------------------
    # Airspaces
    # --------------------------------------------------

    airspaces = []
    i = 1

    while i < len(lines):
        line_number, line = lines[i]
        fields = [field.strip() for field in line.split(";")]

        if len(fields) != 6:
            raise ValueError(
                f"Invalid SPC airspace at line "
                f"{line_number}: {line}"
            )

        if fields[0] != "A":
            raise ValueError(
                f"Expected 'A' at line {line_number}, "
                f"found '{fields[0]}'"
            )

        try:
            number_of_sub_airspaces = int(fields[4])

        except ValueError as error:
            raise ValueError(
                f"Invalid number of sub-airspaces at "
                f"line {line_number}"
            ) from error

        airspace = SpcAirspace(
            marker=fields[0],
            airspace_id=fields[1],
            name=fields[2],
            airspace_type=fields[3],
            number_of_sub_airspaces=number_of_sub_airspaces,
            category=fields[5],
            sub_airspaces=[],
        )

        i += 1

        for _ in range(number_of_sub_airspaces):
            if i >= len(lines):
                raise ValueError(
                    f"Unexpected end of SPC file while reading "
                    f"'{airspace.airspace_id}'"
                )

            sub_line_number, sub_line = lines[i]
            sub_fields = [
                field.strip()
                for field in sub_line.split(";")
            ]

            if len(sub_fields) != 3:
                raise ValueError(
                    f"Invalid SPC sub-airspace at line "
                    f"{sub_line_number}: {sub_line}"
                )

            if sub_fields[0] != "S":
                raise ValueError(
                    f"Expected 'S' at line {sub_line_number}, "
                    f"found '{sub_fields[0]}'"
                )

            airspace.sub_airspaces.append(
                SubAirspace(
                    marker=sub_fields[0],
                    name=sub_fields[1],
                    airspace_type=sub_fields[2],
                )
            )

            i += 1

        airspaces.append(airspace)

    return SpcFile(
        header=header,
        airspaces=airspaces,
    )