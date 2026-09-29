from pathlib import Path

from src.models.inputData import SectorListRecord


def parse_sls(file_path: str | Path) -> list[SectorListRecord]:
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    records = []

    with file_path.open("r", encoding="utf-8", errors="replace") as file:
        for line_number, line in enumerate(file, start=1):
            line = line.strip()

            if not line:
                continue

            fields = line.split()

            if len(fields) != 5:
                raise ValueError(
                    f"Invalid SLS record at line {line_number}. "
                    f"Expected 5 fields, found {len(fields)}."
                )

            try:
                record = SectorListRecord(
                    sector_name=fields[0],
                    volume_sign=fields[1],
                    volume_name=fields[2],
                    volume_bottom_level=float(fields[3]),
                    volume_top_level=float(fields[4]),
                )

            except ValueError as error:
                raise ValueError(
                    f"Invalid SLS data at line {line_number}: {line}"
                ) from error

            records.append(record)

    return records