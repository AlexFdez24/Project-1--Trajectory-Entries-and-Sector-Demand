from datetime import datetime
from pathlib import Path

from src.models.inputData import (
    FileHeader,
    OpeningSchemeFile,
    OpeningSchemeRecord,
)

# ==============================================================================================================================================
# Function: parse_cos
# Description: Parses COS (Opening Scheme) data files, extracting optional file header metadata and detailed opening schedule records 
#              containing dates, ACC identifiers, active configuration names, and operational time windows.
#
# Inputs:
#   file_path         : Path to the target COS file [str | Path].
#
# Outputs:
#   OpeningSchemeFile : Parsed file container holding optional header metadata and the list of OpeningSchemeRecord entries [OpeningSchemeFile].
# ==============================================================================================================================================
def parse_cos(file_path: str | Path) -> OpeningSchemeFile:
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
        raise ValueError("Empty COS file")

    header = None
    start_index = 0

    first_line_number, first_line = lines[0]

    if first_line.startswith("#;"):
        fields = [
            field.strip()
            for field in first_line.split(";")
        ]

        if len(fields) != 8:
            raise ValueError(
                f"Invalid COS header at line {first_line_number}"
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
                f"Invalid COS header: {first_line}"
            ) from error

        start_index = 1

    records = []

    for line_number, line in lines[start_index:]:
        fields = [
            field.strip()
            for field in line.split(";")
        ]

        if len(fields) != 6:
            raise ValueError(
                f"Invalid COS record at line "
                f"{line_number}: {line}"
            )

        try:
            record = OpeningSchemeRecord(
                date=datetime.strptime(
                    fields[0],
                    "%d/%m/%Y",
                ).date(),

                acc_name=fields[1],

                start_time=datetime.strptime(
                    fields[2],
                    "%H:%M",
                ).time(),

                end_time=datetime.strptime(
                    fields[3],
                    "%H:%M",
                ).time(),

                configuration_name=fields[4],
                origin=fields[5],
            )

        except ValueError as error:
            raise ValueError(
                f"Invalid COS data at line "
                f"{line_number}: {line}"
            ) from error

        records.append(record)

    return OpeningSchemeFile(
        header=header,
        records=records,
    )