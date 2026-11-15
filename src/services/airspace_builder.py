from collections.abc import Iterable, Sequence
from pathlib import Path

from src.models.inputData import (
    Airblock,
    ConfigurationFile,
    OpeningSchemeFile,
    SectorListRecord,
    SpcFile,
)
from src.models.sectors import (
    Airspace,
    CollapsedSector,
    Configuration,
    ElementarySector,
    OpeningPeriod,
    Volume,
)

COLLAPSED_SECTOR_TYPES = {"CS", "CRSA", "CLUS", "CRAS"}

# ==============================================================================================
# Function: build_airspace
# Description: Join the parsed ARE, SLS, SPC, CFG and COS data into one Airspace
#
# Inputs:
#   airblocks : Sequence[Airblock]
#   sector_list : Sequence[SectorListRecord]
#   spc_file : SpcFile | None = None
#   configuration_file : ConfigurationFile | None = None
#   opening_scheme_file : OpeningSchemeFile | None = None
#   acc_filter : Iterable[str] | None = None
#
# Outputs:
#   return : Airspace
# ==============================================================================================
def build_airspace(
    airblocks: Sequence[Airblock],
    sector_list: Sequence[SectorListRecord],
    spc_file: SpcFile | None = None,
    configuration_file: ConfigurationFile | None = None,
    opening_scheme_file: OpeningSchemeFile | None = None,
    acc_filter: Iterable[str] | None = None,
) -> Airspace:
    selected_accs = set(acc_filter) if acc_filter is not None else None
    unresolved: set[str] = set()

    airblocks_by_name = {airblock.name: airblock for airblock in airblocks}

    elementary_sectors: dict[str, ElementarySector] = {}
    for record in sector_list:
        airblock = airblocks_by_name.get(record.volume_name)
        if airblock is None:
            unresolved.add(record.volume_name)
            continue

        sector = elementary_sectors.setdefault(
            record.sector_name,
            ElementarySector(name=record.sector_name),
        )
        sector.volumes.append(
            Volume(
                airblock_name=airblock.name,
                bottom_level=record.volume_bottom_level,
                top_level=record.volume_top_level,
                points=list(airblock.points),
            )
        )

    collapsed_sectors: dict[str, CollapsedSector] = {}
    if spc_file is not None:
        for record in spc_file.airspaces:
            if record.airspace_type not in COLLAPSED_SECTOR_TYPES:
                continue

            sector_id = record.airspace_id
            collapsed_sectors[sector_id] = CollapsedSector(
                name=sector_id,
                description=record.name,
                airspace_type=record.airspace_type,
                member_names=[member.name for member in record.sub_airspaces],
            )

    known_sector_names = set(elementary_sectors) | set(collapsed_sectors)
    for sector in collapsed_sectors.values():
        for member_name in sector.member_names:
            if member_name not in known_sector_names:
                unresolved.add(member_name)

    configurations: dict[tuple[str, str], Configuration] = {}
    if configuration_file is not None:
        for record in configuration_file.records:
            if selected_accs is not None and record.acc_name not in selected_accs:
                continue

            key = (record.acc_name, record.configuration_name)
            configuration = configurations.setdefault(
                key,
                Configuration(
                    acc_name=record.acc_name,
                    name=record.configuration_name,
                ),
            )

            if record.sector_name not in configuration.sector_names:
                configuration.sector_names.append(record.sector_name)

            if record.sector_name not in known_sector_names:
                unresolved.add(record.sector_name)

    opening_periods: list[OpeningPeriod] = []
    if opening_scheme_file is not None:
        for record in opening_scheme_file.records:
            if selected_accs is not None and record.acc_name not in selected_accs:
                continue

            opening_periods.append(
                OpeningPeriod(
                    day=record.date,
                    acc_name=record.acc_name,
                    configuration_name=record.configuration_name,
                    start_time=record.start_time,
                    end_time=record.end_time,
                    origin=record.origin,
                )
            )

            if (record.acc_name, record.configuration_name) not in configurations:
                unresolved.add(f"{record.acc_name}/{record.configuration_name}")

    return Airspace(
        elementary_sectors=elementary_sectors,
        collapsed_sectors=collapsed_sectors,
        configurations=configurations,
        opening_periods=opening_periods,
        unresolved_names=sorted(unresolved),
    )

# ==============================================================================================
# Function: load_airspace
# Description: Parse the input files and build the linked Airspace model.
#
# Inputs:
#   are_path : str | Path
#   sls_path : str | Path
#   spc_path : str | Path | None = None
#   cfg_path : str | Path | None = None
#   cos_path : str | Path | None = None
#   acc_filter : Iterable[str] | None = None
#
# Outputs:
#   return : Airspace
# ==============================================================================================
def load_airspace(
    are_path: str | Path,
    sls_path: str | Path,
    spc_path: str | Path | None = None,
    cfg_path: str | Path | None = None,
    cos_path: str | Path | None = None,
    acc_filter: Iterable[str] | None = None,
) -> Airspace:
    from src.parsers.are_parser import parse_are
    from src.parsers.cfg_parser import parse_cfg
    from src.parsers.cos_parser import parse_cos
    from src.parsers.sls_parser import parse_sls
    from src.parsers.spc_parser import parse_spc

    return build_airspace(
        airblocks=parse_are(are_path),
        sector_list=parse_sls(sls_path),
        spc_file=parse_spc(spc_path) if spc_path is not None else None,
        configuration_file=parse_cfg(cfg_path) if cfg_path is not None else None,
        opening_scheme_file=parse_cos(cos_path) if cos_path is not None else None,
        acc_filter=acc_filter,
    )