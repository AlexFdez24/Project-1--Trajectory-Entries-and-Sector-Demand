from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pytest

DAY = date(2016, 7, 28)

# ==============================================================================================
# Function: at
# Description: Provides a test helper for at.
#
# Inputs:
#   hour                : Hour used by the test [int].
#   minute              : Minute used by the test [int].
#   second              : Second used by the test [int].
#
# Outputs:
#   return              : Value produced by the helper [datetime].
# ==============================================================================================
def at(hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime(2016, 7, 28, hour, minute, second)

# ==============================================================================================
# Function: _so6_line
# Description: Provides a test helper for so6 line.
#
# Inputs:
#   flight_id           : Flight id used by the test [int].
#   begin               : Begin used by the test [str].
#   end                 : End time or final value used by the test [str].
#   level               : Level used by the test [int].
#   start_lon           : Start lon used by the test [int].
#   end_lon             : End lon used by the test [int].
#   lat                 : Lat used by the test [int].
#
# Outputs:
#   return              : Value produced by the helper [str].
# ==============================================================================================
def _so6_line(
    flight_id: int, begin: str, end: str, level: int,
    *, start_lon: int = -10, end_lon: int = 20, lat: int = 5,
) -> str:
    fields = [
        f"SEG{flight_id}", "LEBL", "LEMD", "A320", begin, end,
        str(level), str(level), "0", f"TST{flight_id:03d}",
        "160728", "160728", str(lat), str(start_lon),
        str(lat), str(end_lon), str(flight_id), "1", "30.0", "0",
    ]
    assert len(fields) == 20
    return " ".join(fields)

@pytest.fixture

# ==============================================================================================
# Function: synthetic_files
# Description: Provides a test helper for synthetic files.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Value produced by the helper [dict[str, Path]].
# ==============================================================================================
def synthetic_files(tmp_path: Path) -> dict[str, Path]:
    inputs = {
        "ARE": (
            "4 5 5 0 100 600 0 0 0 0 0 0 0 0 BLOCK\n"
            "0 0\n0 10\n10 10\n10 0\n"
        ),
        "SLS": "CORE + BLOCK 100 400\nHIGH + BLOCK 400 600\n",
        "SPC": "A;MERGED;Merged sector;CS;2;_\nS;CORE;ES\nS;HIGH;ES\n",
        "CFG": (
            "TESTACC;MAIN;CORE\nTESTACC;MAIN;HIGH\n"
            "TESTACC;LATER;HIGH\nOTHERACC;OUTSIDE;CORE\n"
        ),
        "COS": (
            "28/07/2016;TESTACC;09:00;10:59;MAIN;E\n"
            "28/07/2016;TESTACC;11:00;12:59;LATER;E\n"
            "28/07/2016;OTHERACC;09:00;11:59;OUTSIDE;E\n"
        ),
        "SO6": "\n".join([
            _so6_line(1, "100000", "103000", 300),
            _so6_line(2, "102000", "105000", 300),
            _so6_line(3, "103500", "110500", 300),
            _so6_line(4, "111500", "114500", 450),
            _so6_line(5, "100000", "103000", 650),
            _so6_line(6, "111500", "114500", 300),
        ]) + "\n",
        "CAPACITY": "Sector;Capacity\nCORE;2\nHIGH;4\nBAD;0\n",
        "ACCS": "# list of ACCs\nTESTACC\n\n",
    }
    suffixes = {
        "ARE": "are", "SLS": "sls", "SPC": "spc", "CFG": "cfg",
        "COS": "cos", "SO6": "so6", "CAPACITY": "csv", "ACCS": "txt",
    }
    paths: dict[str, Path] = {}
    for key, content in inputs.items():
        path = tmp_path / f"scenario.{suffixes[key]}"
        path.write_text(content, encoding="utf-8")
        paths[key] = path
    return paths

@pytest.fixture

# ==============================================================================================
# Function: synthetic_pipeline
# Description: Provides a test helper for synthetic pipeline.
#
# Inputs:
#   synthetic_files     : Synthetic files used by the test [dict[str, Path]].
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
def synthetic_pipeline(synthetic_files: dict[str, Path]):
    from src.parsers.accs_parser import parse_accs
    from src.parsers.csv_parser import read_capacities_from_csv
    from src.parsers.so6_parser import parse_so6
    from src.services.airspace_builder import load_airspace
    from src.services.trajectory_entry_detector import detect_entries

    paths = synthetic_files
    airspace = load_airspace(
        paths["ARE"], paths["SLS"], paths["SPC"], paths["CFG"],
        paths["COS"], acc_filter=parse_accs(paths["ACCS"]),
    )
    trajectories = parse_so6(paths["SO6"])
    capacities, invalid = read_capacities_from_csv(str(paths["CAPACITY"]))
    capacity_by_sector = {c.sector_name: c.hourly_capacity for c in capacities}
    entries = detect_entries(
        trajectories, airspace, minimum_time_seconds=30,
        reentry_time_seconds=60,
    )
    return {
        "paths": paths,
        "airspace": airspace,
        "trajectories": trajectories,
        "capacities": capacity_by_sector,
        "invalid_capacities": invalid,
        "entries": entries,
    }

# ==============================================================================================
# Function: pytest_addoption
# Description: Provides a test helper for pytest addoption.
#
# Inputs:
#   parser              : Parser used by the test [pytest.Parser].
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
def pytest_addoption(parser):
    parser.addoption(
        "--run-full-dataset", action="store_true", default=False,
        help="Run the ~15-50 s, memory-intensive SO6 regression on supplied files",
    )
    parser.addoption(
        "--run-gui", action="store_true", default=False,
        help="Enable optional Qt desktop smoke tests (requires PySide6/display)",
    )

# ==============================================================================================
# Function: pytest_collection_modifyitems
# Description: Provides a test helper for pytest collection modifyitems.
#
# Inputs:
#   config              : Config used by the test [pytest.Config].
#   items               : Items used by the test [list[pytest.Item]].
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
def pytest_collection_modifyitems(config, items):
    legacy_tests = Path(__file__).resolve().parent
    unit_tests = legacy_tests / "unit"
    for item in items:
        if Path(item.path).parent.resolve() in (legacy_tests, unit_tests):
            item.add_marker(pytest.mark.unit)
            if "real" in item.name:
                item.add_marker(pytest.mark.real_data)
        if "slow" in item.keywords and not config.getoption("--run-full-dataset"):
            item.add_marker(pytest.mark.skip(reason="Use --run-full-dataset for full SO6 regression"))
        if "gui" in item.keywords and not config.getoption("--run-gui"):
            item.add_marker(pytest.mark.skip(reason="Use --run-gui on a desktop with Qt"))