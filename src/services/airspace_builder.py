"""Build the linked Airspace domain model from parsed data structures.

Typical usage
-------------
    from src.services.airspace_builder import load_airspace

    airspace = load_airspace(
        are_path="data/airblock.are",
        sls_path="data/elementary_sector.sls",
        spc_path="data/airspace.spc",
        cfg_path="data/Configuration_1608.cfg",
        cos_path="data/opening_scheme.cos",
        acc_filter=["LECBCTAE", "LECBCTAW"],
    )
"""

from __future__ import annotations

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

# SPC airspace types that indicate a collapsed sector
COLLAPSED_SECTOR_TYPES: frozenset[str] = frozenset({"CS", "CRSA", "CLUS", "CRAS"})


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def build_airspace(
    airblocks: Sequence[Airblock],
    sector_list: Sequence[SectorListRecord],
    spc_file: SpcFile | None = None,
    configuration_file: ConfigurationFile | None = None,
    opening_scheme_file: OpeningSchemeFile | None = None,
    acc_filter: Iterable[str] | None = None,
    collapsed_types: Iterable[str] = COLLAPSED_SECTOR_TYPES,
) -> Airspace:
    """Assemble an :class:`Airspace` from already-parsed data structures.

    Parameters
    ----------
    airblocks:
        Parsed ARE records (list of Airblock).
    sector_list:
        Parsed SLS records mapping elementary sector → airblock + levels.
    spc_file:
        Parsed SPC file with collapsed-sector definitions (optional).
    configuration_file:
        Parsed CFG file with configuration → sector mappings (optional).
    opening_scheme_file:
        Parsed COS file with opening periods (optional).
    acc_filter:
        If given, only configurations / opening periods for these ACCs are
        included.  The filter is applied case-sensitively.
    collapsed_types:
        SPC airspace-type codes that denote a collapsed sector.

    Returns
    -------
    Airspace
    """
    acc_set: frozenset[str] | None = (
        frozenset(acc_filter) if acc_filter is not None else None
    )
    collapsed_type_set = frozenset(collapsed_types)
    unresolved: list[str] = []

    # ------------------------------------------------------------------
    # 1. Index airblocks by name
    # ------------------------------------------------------------------
    airblock_index: dict[str, Airblock] = {ab.name: ab for ab in airblocks}

    # ------------------------------------------------------------------
    # 2. Build ElementarySectors from SLS records
    # ------------------------------------------------------------------
    elementary_sectors: dict[str, ElementarySector] = {}

    for rec in sector_list:
        es = elementary_sectors.setdefault(rec.sector_name, ElementarySector(name=rec.sector_name))
        ab = airblock_index.get(rec.volume_name)
        if ab is None:
            unresolved.append(rec.volume_name)
            continue
        volume = Volume(
            airblock_name=rec.volume_name,
            bottom_level=rec.volume_bottom_level,
            top_level=rec.volume_top_level,
            points=list(ab.points),
        )
        es.volumes.append(volume)

    # ------------------------------------------------------------------
    # 3. Build CollapsedSectors from SPC file
    # ------------------------------------------------------------------
    collapsed_sectors: dict[str, CollapsedSector] = {}

    if spc_file is not None:
        for spc_airspace in spc_file.airspaces:
            if spc_airspace.airspace_type not in collapsed_type_set:
                continue
            cs = CollapsedSector(
                name=spc_airspace.name,
                airspace_type=spc_airspace.airspace_type,
                member_names=[sub.name for sub in spc_airspace.sub_airspaces],
            )
            collapsed_sectors[cs.name] = cs

    # ------------------------------------------------------------------
    # 4. Build Configurations from CFG file
    # ------------------------------------------------------------------
    configurations: dict[tuple[str, str], Configuration] = {}

    if configuration_file is not None:
        for rec in configuration_file.records:
            if acc_set is not None and rec.acc_name not in acc_set:
                continue
            key = (rec.acc_name, rec.configuration_name)
            cfg = configurations.setdefault(
                key,
                Configuration(acc_name=rec.acc_name, name=rec.configuration_name),
            )
            if rec.sector_name not in cfg.sector_names:
                cfg.sector_names.append(rec.sector_name)

    # ------------------------------------------------------------------
    # 5. Build OpeningPeriods from COS file
    # ------------------------------------------------------------------
    opening_periods: list[OpeningPeriod] = []

    if opening_scheme_file is not None:
        for rec in opening_scheme_file.records:
            if acc_set is not None and rec.acc_name not in acc_set:
                continue
            period = OpeningPeriod(
                day=rec.date,
                acc_name=rec.acc_name,
                configuration_name=rec.configuration_name,
                start_time=rec.start_time,
                end_time=rec.end_time,
                origin=rec.origin,
            )
            opening_periods.append(period)

    return Airspace(
        elementary_sectors=elementary_sectors,
        collapsed_sectors=collapsed_sectors,
        configurations=configurations,
        opening_periods=opening_periods,
        unresolved_names=unresolved,
    )


def load_airspace(
    are_path: str | Path,
    sls_path: str | Path,
    spc_path: str | Path | None = None,
    cfg_path: str | Path | None = None,
    cos_path: str | Path | None = None,
    acc_filter: Iterable[str] | None = None,
) -> Airspace:
    """Parse all files and build an :class:`Airspace` in one call.

    Parameters
    ----------
    are_path:
        Path to the .are airblock file.
    sls_path:
        Path to the .sls elementary-sector list file.
    spc_path:
        Path to the .spc collapsed-sector file (optional).
    cfg_path:
        Path to the .cfg configuration file (optional).
    cos_path:
        Path to the .cos opening-scheme file (optional).
    acc_filter:
        If given, limit to these ACC names (from accs.txt for example).

    Returns
    -------
    Airspace
    """
    from src.parsers.are_parser import parse_are
    from src.parsers.cfg_parser import parse_cfg
    from src.parsers.cos_parser import parse_cos
    from src.parsers.sls_parser import parse_sls
    from src.parsers.spc_parser import parse_spc

    airblocks = parse_are(are_path)
    sector_list = parse_sls(sls_path)
    spc_file = parse_spc(spc_path) if spc_path is not None else None
    cfg_file = parse_cfg(cfg_path) if cfg_path is not None else None
    cos_file = parse_cos(cos_path) if cos_path is not None else None

    return build_airspace(
        airblocks=airblocks,
        sector_list=sector_list,
        spc_file=spc_file,
        configuration_file=cfg_file,
        opening_scheme_file=cos_file,
        acc_filter=acc_filter,
    )
