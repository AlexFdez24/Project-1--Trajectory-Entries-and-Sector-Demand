import csv
from datetime import timedelta

import pytest

from src.services.demand_calculator import EntryWindowIndex, active_intervals_by_sector, calculate_demand
from src.services.demand_exporter import (
    collect_overview_demand_rows, daily_sample_times, export_overview_demand_csv,
)
from src.services.entry_exporter import export_entries_csv
from tests.conftest import DAY, at

pytestmark = pytest.mark.system

# ==============================================================================================
# Function: _read_csv
# Description: Provides a test helper for read csv.
#
# Inputs:
#   path                : Path to the input or output file [Path].
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
def _read_csv(path):
    with path.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file, delimiter=";"))

# ==============================================================================================
# Function: test_from_all_raw_files_to_four_reproducible_trajectory_entries
# Description: Verifies from all raw files to four reproducible trajectory entries.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_from_all_raw_files_to_four_reproducible_trajectory_entries(synthetic_pipeline, tmp_path):
    scenario = synthetic_pipeline
    entries = scenario["entries"]
    assert len(scenario["trajectories"]) == 6
    assert len(entries) == 4
    csv_path = export_entries_csv(entries, tmp_path / "entries.csv", include_date=True)
    rows = _read_csv(csv_path)
    assert len(rows) == 4
    assert [int(row["Trajectory"]) for row in rows] == [1, 2, 3, 4]
    for row in rows:
        assert row["Date"] == "2016-07-28"
        assert int(row["Duration_s"]) == 600

# ==============================================================================================
# Function: test_window_and_day_demand_export_are_consistent
# Description: Verifies window and day demand export are consistent.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_window_and_day_demand_export_are_consistent(synthetic_pipeline, tmp_path):
    data = synthetic_pipeline
    index = EntryWindowIndex(data["entries"])
    day = daily_sample_times(DAY, step_minutes=15)
    assert len(day) == 96
    daily_rows = collect_overview_demand_rows(
        data["airspace"], index, data["capacities"], day, 30,
        centre="TESTACC", flight_level=300,
    )
    window_rows = collect_overview_demand_rows(
        data["airspace"], index, data["capacities"], [at(10, 30)], 30,
        centre="TESTACC", flight_level=300,
    )
    daily_csv = _read_csv(export_overview_demand_csv(daily_rows, tmp_path / "daily_demand.csv"))
    window_csv = _read_csv(export_overview_demand_csv(window_rows, tmp_path / "window_demand.csv"))
    assert len(window_csv) == 1
    assert window_csv[0]["Overloaded"] == "YES"
    assert [row for row in daily_csv if row["WindowStart"] == "2016-07-28 10:30:00"] == window_csv
    assert len(daily_rows) == 8
    assert all(row["Sector"] == "CORE" for row in daily_csv)

# ==============================================================================================
# Function: test_detector_demand_and_export_use_compatible_active_periods
# Description: Verifies detector demand and export use compatible active periods.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_detector_demand_and_export_use_compatible_active_periods(synthetic_pipeline):
    scenario = synthetic_pipeline
    active = active_intervals_by_sector(scenario["airspace"])
    assert active["CORE"] == [(at(9), at(11))]
    assert active["HIGH"] == [(at(9), at(13))]
    demand = calculate_demand(
        scenario["entries"], scenario["capacities"], active_intervals=active,
        origin=at(10), window_minutes=30, step_minutes=15,
    )
    assert all(row.window_end == row.window_start + timedelta(minutes=30) for row in demand)
    assert all(row.capacity > 0 for row in demand)
    assert any(row.sector_name == "CORE" and row.window_start == at(10, 30)
               and row.demand == 2 and row.overloaded for row in demand)