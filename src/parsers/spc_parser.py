from datetime import datetime
from pathlib import Path

from src.models.inputData import (
    FileHeader,
    SpcAirspace,
    SpcFile,
    SubAirspace,
)


def parse_spc(file_path: str | Path) -> SpcFile:
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    with file_path.open(
        "r",
        encoding="utf-8",
        errors="replace",
    ) as file:
        lines = [
            (line_number, line.strip())
            for line_number, line in enumerate(file, start=1)
            if line.strip()
        ]

    if not lines:
        raise ValueError("Empty SPC file")

    header = None
    airac_cycle = None
    start_index = 0

    first_line_number, first_line = lines[0]

    # --------------------------------------------------
    # Full header
    # Example:
    # #;AIRSPACE;2;383;20140206;20140305;4082;EAR_P
    # --------------------------------------------------

    if first_line.startswith("#;"):
        fields = [
            field.strip()
            for field in first_line.split(";")
        ]

        if len(fields) != 8:
            raise ValueError(
                f"Invalid SPC header at line "
                f"{first_line_number}: {first_line}"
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

            airac_cycle = header.airac_cycle

        except ValueError as error:
            raise ValueError(
                f"Invalid SPC header at line "
                f"{first_line_number}: {first_line}"
            ) from error

        start_index = 1

    # --------------------------------------------------
    # Simplified real format
    # Example:
    # 6164
    #
    # This value is the NM AIRAC cycle
    # --------------------------------------------------

    elif first_line.isdigit():
        airac_cycle = int(first_line)
        start_index = 1

    # --------------------------------------------------
    # No header
    # --------------------------------------------------

    else:
        start_index = 0

    # --------------------------------------------------
    # Airspaces
    # --------------------------------------------------

    airspaces = []
    i = start_index

    while i < len(lines):

        line_number, line = lines[i]

        fields = [
            field.strip()
            for field in line.split(";")
        ]

        # Official format:
        # A;ID;NAME;TYPE;N;CATEGORY
        #
        # Real project format:
        # A;ID;NAME;TYPE;N
        if len(fields) not in (5, 6):
            raise ValueError(
                f"Invalid SPC airspace at line "
                f"{line_number}. Expected 5 or 6 fields, "
                f"found {len(fields)}: {line}"
            )

        if fields[0] != "A":
            raise ValueError(
                f"Expected 'A' at line {line_number}, "
                f"found '{fields[0]}': {line}"
            )

        try:
            number_of_sub_airspaces = int(fields[4])

        except ValueError as error:
            raise ValueError(
                f"Invalid number of sub-airspaces at "
                f"line {line_number}: {line}"
            ) from error

        category = (
            fields[5]
            if len(fields) == 6
            else None
        )

        airspace = SpcAirspace(
            marker=fields[0],
            airspace_id=fields[1],
            name=fields[2],
            airspace_type=fields[3],
            number_of_sub_airspaces=number_of_sub_airspaces,
            category=category,
            sub_airspaces=[],
        )

        i += 1

        # --------------------------------------------------
        # Sub-airspaces
        # --------------------------------------------------

        for _ in range(number_of_sub_airspaces):

            if i >= len(lines):
                raise ValueError(
                    f"Unexpected end of SPC file while reading "
                    f"sub-airspaces of '{airspace.airspace_id}'"
                )

            sub_line_number, sub_line = lines[i]

            sub_fields = [
                field.strip()
                for field in sub_line.split(";")
            ]

            if len(sub_fields) != 3:
                raise ValueError(
                    f"Invalid SPC sub-airspace at line "
                    f"{sub_line_number}. Expected 3 fields, "
                    f"found {len(sub_fields)}: {sub_line}"
                )

            if sub_fields[0] != "S":
                raise ValueError(
                    f"Expected 'S' at line "
                    f"{sub_line_number}, "
                    f"found '{sub_fields[0]}': {sub_line}"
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
        airac_cycle=airac_cycle,
        airspaces=airspaces,
    )