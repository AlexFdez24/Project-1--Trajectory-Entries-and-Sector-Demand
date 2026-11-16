import csv

import pytest

from src.services.demand_calculator import EntryWindowIndex
from src.services.demand_exporter import (
    OverviewDemandRow, collect_overview_demand_rows, export_demand_csv,
    export_overview_demand_csv,
)
from src.services.entry_exporter import export_entries_csv
from tests.conftest import at

pytestmark = pytest.mark.integration

# ==============================================================================================
# Function: csv_rows
# Description: Provides a test helper for csv rows.
#
# Inputs:
#   path                : Path to the input or output file [Path].
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
def csv_rows(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream, delimiter=";"))

# ==============================================================================================
# Function: test_entry_export_keeps_date_ids_and_original_stay_length
# Description: Verifies entry export keeps date ids and original stay length.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_entry_export_keeps_date_ids_and_original_stay_length(synthetic_pipeline, tmp_path):
    entries = synthetic_pipeline["entries"]
    path = export_entries_csv(entries[::-1], tmp_path / "all_entries.csv", include_date=True)
    rows = csv_rows(path)
    assert len(rows) == 4
    assert list(rows[0]) == ["Trajectory", "Date", "Sector", "Entry", "Exit", "Duration_s"]
    assert [(row["Trajectory"], row["Sector"], row["Entry"], row["Duration_s"]) for row in rows] == [
        ("1", "CORE", "10:10:00", "600"),
        ("2", "CORE", "10:30:00", "600"),
        ("3", "CORE", "10:45:00", "600"),
        ("4", "HIGH", "11:25:00", "600"),
    ]
    assert all(row["Date"] == "2016-07-28" for row in rows)

# ==============================================================================================
# Function: test_window_entry_export_is_half_open
# Description: Verifies window entry export is half open.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_window_entry_export_is_half_open(synthetic_pipeline, tmp_path):
    index = EntryWindowIndex(synthetic_pipeline["entries"])
    selected = index.for_sector("CORE", at(10, 30), at(11, 0))
    rows = csv_rows(export_entries_csv(selected, tmp_path / "window_entries.csv", include_date=True))
    assert [row["Trajectory"] for row in rows] == ["2", "3"]

# ==============================================================================================
# Function: test_overview_export_uses_same_rows_as_screen
# Description: Verifies overview export uses same rows as screen.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_overview_export_uses_same_rows_as_screen(synthetic_pipeline, tmp_path):
    scenario = synthetic_pipeline
    selected = collect_overview_demand_rows(
        scenario["airspace"], EntryWindowIndex(scenario["entries"]),
        scenario["capacities"], [at(10, 30)], 30,
        centre="TESTACC", flight_level=300,
    )
    rows = csv_rows(export_overview_demand_csv(selected, tmp_path / "window_demand.csv"))
    assert rows == [{
        "Sector": "CORE", "WindowStart": "2016-07-28 10:30:00",
        "WindowEnd": "2016-07-28 11:00:00", "Entries": "2",
        "Capacity": "1", "UsagePercent": "200", "Overloaded": "YES",
    }]

# ==============================================================================================
# Function: test_overview_export_preserves_unknown_capacity_without_false_status
# Description: Verifies overview export preserves unknown capacity without false status.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_overview_export_preserves_unknown_capacity_without_false_status(tmp_path):
    rows = [
        OverviewDemandRow("UNCAPPED", at(10), at(10, 30), 3, None),
        OverviewDemandRow("ZERO", at(10), at(10, 30), 1, 0),
        OverviewDemandRow("AT_LIMIT", at(10), at(10, 30), 1, 1),
    ]
    result = csv_rows(export_overview_demand_csv(rows, tmp_path / "uncapped.csv"))
    assert [(r["Sector"], r["UsagePercent"], r["Overloaded"]) for r in result] == [
        ("UNCAPPED", "", ""), ("ZERO", "", ""), ("AT_LIMIT", "100", "NO"),
    ]

# ==============================================================================================
# Function: test_capacity_validation_prevents_malformed_rows_from_being_counted
# Description: Verifies capacity validation prevents malformed rows from being counted.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_capacity_validation_prevents_malformed_rows_from_being_counted(synthetic_pipeline):
    scenario = synthetic_pipeline
    assert scenario["capacities"] == {"CORE": 2, "HIGH": 4}
    assert len(scenario["invalid_capacities"]) == 1
    assert scenario["invalid_capacities"][0]["sector_name"] == "BAD"

# ==============================================================================================
# Function: test_export_handles_empty_demand_collection
# Description: Verifies export handles empty demand collection.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_export_handles_empty_demand_collection(tmp_path):
    rows = csv_rows(export_demand_csv([], tmp_path / "no_demand.csv", overview_columns=True))
    assert rows == []
    assert (tmp_path / "no_demand.csv").read_text(encoding="utf-8").startswith("Sector;")