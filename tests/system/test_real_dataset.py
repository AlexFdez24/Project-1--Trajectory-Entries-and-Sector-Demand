from pathlib import Path

import pytest

from src.parsers.accs_parser import parse_accs
from src.parsers.csv_parser import read_capacities_from_csv
from src.parsers.so6_parser import parse_so6
from src.services.airspace_builder import load_airspace
from src.services.trajectory_entry_detector import detect_entries

pytestmark = [pytest.mark.system, pytest.mark.real_data]
DATA = Path(__file__).resolve().parents[2] / "data"
AIRSPACE_FILES = ["sectors_1608.are", "sectors_1608.sls", "Airspace_1608.spc", "Configuration_1608.cfg", "OpeningScheme_1608.cos"]

# ==============================================================================================
# Function: _require_files
# Description: Provides a test helper for require files.
#
# Inputs:
#   names               : Names used by the test [str].
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
def _require_files(*names: str):
    if not all((DATA / name).exists() for name in names):
        pytest.skip("The optional example data/ files are not available")

# ==============================================================================================
# Function: _load
# Description: Provides a test helper for load.
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
def _load():
    return load_airspace(
        DATA / AIRSPACE_FILES[0], DATA / AIRSPACE_FILES[1],
        DATA / AIRSPACE_FILES[2], DATA / AIRSPACE_FILES[3],
        DATA / AIRSPACE_FILES[4], acc_filter=parse_accs(DATA / "accs.txt"),
    )

# ==============================================================================================
# Function: test_supplied_airspace_can_be_built_without_unresolved_references
# Description: Verifies supplied airspace can be built without unresolved references.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_supplied_airspace_can_be_built_without_unresolved_references():
    _require_files(*AIRSPACE_FILES, "accs.txt", "capacity_sector_level.csv")
    airspace = _load()
    assert len(airspace.elementary_sectors) == 5262
    assert len(airspace.configurations) == 356
    assert len(airspace.opening_periods) == 2398
    assert airspace.unresolved_names == []
    capacities, invalid = read_capacities_from_csv(str(DATA / "capacity_sector_level.csv"))
    assert capacities
    assert isinstance(invalid, list)

@pytest.mark.slow

# ==============================================================================================
# Function: test_20160728_full_so6_entry_count_regression
# Description: Verifies 20160728 full so6 entry count regression.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_20160728_full_so6_entry_count_regression():
    _require_files(*AIRSPACE_FILES, "accs.txt", "20160728Initial_initial.so6")
    airspace = _load()
    flights = parse_so6(DATA / "20160728Initial_initial.so6")
    assert len(flights) == 6301
    assert sum(len(t.segments) for t in flights) == 346102
    entries = detect_entries(
        flights, airspace, minimum_time_seconds=30, reentry_time_seconds=60,
    )
    assert len(entries) == 25505
    assert all(e.exit_time >= e.entry_time and e.duration_seconds >= 30 for e in entries)