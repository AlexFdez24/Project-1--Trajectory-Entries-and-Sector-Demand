"""
python -m pytest tests/acceptance/ -v 
"""
from datetime import timedelta

import pytest

from src.services.analysis_features import configuration_changes, find_daily_hotspots
from src.services.demand_calculator import EntryWindowIndex
from src.services.demand_exporter import collect_overview_demand_rows
from tests.conftest import DAY, at

pytestmark = pytest.mark.acceptance

# ==============================================================================================
# Function: test_req_01_import_valid_files_and_report_invalid_capacities
# Description: Verifies req 01 import valid files and report invalid capacities.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_req_01_import_valid_files_and_report_invalid_capacities(synthetic_pipeline):
    assert len(synthetic_pipeline["airspace"].elementary_sectors) == 2
    assert len(synthetic_pipeline["trajectories"]) == 6
    assert synthetic_pipeline["invalid_capacities"][0]["sector_name"] == "BAD"

# ==============================================================================================
# Function: test_req_02_entry_detection_excludes_unopened_sector_and_out_of_range_flight
# Description: Verifies req 02 entry detection excludes unopened sector and out of range flight.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_req_02_entry_detection_excludes_unopened_sector_and_out_of_range_flight(synthetic_pipeline):
    assert {(row.flight_identifier, row.sector_name) for row in synthetic_pipeline["entries"]} == {
        (1, "CORE"), (2, "CORE"), (3, "CORE"), (4, "HIGH"),
    }

@pytest.mark.parametrize(
    ("start", "expected_ids"), [
        (at(10), [1]),
        (at(10, 15), [2]),
        (at(10, 30), [2, 3]),
        (at(10, 45), [3]),
        (at(11), []),
    ],
)

# ==============================================================================================
# Function: test_req_03_half_open_window_counts
# Description: Verifies req 03 half open window counts.
#
# Inputs:
#   start               : Start time or initial value used by the test [datetime].
#   expected_ids        : Expected identifiers used for comparison [list[int] | list[]].
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_req_03_half_open_window_counts(start, expected_ids, synthetic_pipeline):
    index = EntryWindowIndex(synthetic_pipeline["entries"])
    selected = index.for_sector("CORE", start, start + timedelta(minutes=30))
    assert [entry.flight_identifier for entry in selected] == expected_ids

# ==============================================================================================
# Function: test_req_04_capacity_and_overload_use_strict_greater_than
# Description: Verifies req 04 capacity and overload use strict greater than.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_req_04_capacity_and_overload_use_strict_greater_than(synthetic_pipeline):
    scenario = synthetic_pipeline
    rows = collect_overview_demand_rows(
        scenario["airspace"], EntryWindowIndex(scenario["entries"]),
        scenario["capacities"], [at(10), at(10, 30)], 30,
        centre="TESTACC", flight_level=300,
    )
    assert [(row.entries, row.capacity, row.overloaded) for row in rows] == [
        (1, 1, False), (2, 1, True),
    ]

# ==============================================================================================
# Function: test_req_05_hotspots_match_same_window_data_as_overview
# Description: Verifies req 05 hotspots match same window data as overview.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_req_05_hotspots_match_same_window_data_as_overview(synthetic_pipeline):
    scenario = synthetic_pipeline
    index = EntryWindowIndex(scenario["entries"])
    hotspots = find_daily_hotspots(
        scenario["airspace"], index, scenario["capacities"], DAY,
        window_minutes=30, step_minutes=15, centre="TESTACC", flight_level=300,
    )
    rows = collect_overview_demand_rows(
        scenario["airspace"], index, scenario["capacities"], [at(10, 30)], 30,
        centre="TESTACC", flight_level=300,
    )
    assert hotspots[0].start == rows[0].start
    assert hotspots[0].entries == rows[0].entries

# ==============================================================================================
# Function: test_req_06_configuration_changes_honor_flight_level_filter
# Description: Verifies req 06 configuration changes honor flight level filter.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_req_06_configuration_changes_honor_flight_level_filter(synthetic_pipeline):
    airspace = synthetic_pipeline["airspace"]
    at_300 = configuration_changes(airspace, DAY, "TESTACC", flight_level=300)
    at_450 = configuration_changes(airspace, DAY, "TESTACC", flight_level=450)
    assert any(e.minute == 660 and e.removed == ("CORE",) for e in at_300)
    assert not any(e.minute == 660 for e in at_450)