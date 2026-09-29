from datetime import date
from pathlib import Path

from src.models.inputData import ConfigurationFile, ConfigurationRecord, FileHeader


def parse_cfg(file_path: str | Path) -> ConfigurationFile:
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
        raise ValueError(f"Empty CFG file: {file_path}")

    # La cabecera "#;CONFIGURATION;..." es opcional: algunos ficheros
    # reales (como Configuration_1608.cfg) empiezan directo con los datos.
    first_line_number, first_line = lines[0]

    if first_line.startswith("#"):
        header = _parse_header(first_line, first_line_number)
        data_lines = lines[1:]
    else:
        header = None
        data_lines = lines

    records = []

    for line_number, line in data_lines:
        fields = line.split(";")

        if len(fields) != 3:
            raise ValueError(
                f"Invalid CFG record at line {line_number}. "
                f"Expected 3 fields, found {len(fields)}."
            )

        acc_name, configuration_name, sector_name = (f.strip() for f in fields)

        records.append(
            ConfigurationRecord(
                acc_name=acc_name,
                configuration_name=configuration_name,
                sector_name=sector_name,
            )
        )

    return ConfigurationFile(header=header, records=records)


def _parse_header(line: str, line_number: int) -> FileHeader:
    fields = line.split(";")

    if len(fields) != 8:
        raise ValueError(
            f"Invalid CFG header at line {line_number}. "
            f"Expected 8 fields, found {len(fields)}."
        )

    try:
        marker = fields[0].strip()
        file_type = fields[1].strip()
        version = int(fields[2])
        airac_cycle = int(fields[3])
        airac_start_date = _parse_yyyymmdd(fields[4])
        airac_end_date = _parse_yyyymmdd(fields[5])
        number_of_records = int(fields[6])
        datasource = fields[7].strip()

    except ValueError as error:
        raise ValueError(f"Invalid CFG header at line {line_number}: {line}") from error

    return FileHeader(
        marker=marker,
        file_type=file_type,
        version=version,
        airac_cycle=airac_cycle,
        airac_start_date=airac_start_date,
        airac_end_date=airac_end_date,
        number_of_records=number_of_records,
        datasource=datasource,
    )


def _parse_yyyymmdd(value: str) -> date:
    value = value.strip()
    return date(int(value[0:4]), int(value[4:6]), int(value[6:8]))