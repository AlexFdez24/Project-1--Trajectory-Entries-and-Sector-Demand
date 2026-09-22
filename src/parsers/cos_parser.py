from datetime import datetime
from pathlib import Path

from src.models.airspace import (
    FileHeader,
    OpeningSchemeFile,
    OpeningSchemeRecord,
)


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

    # --------------------------------------------------
    # File header
    # --------------------------------------------------

    header_line_number, header_line = lines[0]
    fields = [field.strip() for field in header_line.split(";")]

    if len(fields) != 8:
        raise ValueError(
            f"Invalid COS header at line {header_line_number}"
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
            f"Invalid COS header: {header_line}"
        ) from error

    # --------------------------------------------------
    # Records
    # --------------------------------------------------

    records = []

    for line_number, line in lines[1:]:
        fields = [field.strip() for field in line.split(";")]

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