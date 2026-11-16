import csv
from datetime import datetime

from src.models.demand import Demand
from src.services.demand_exporter import export_demand_csv

# ==============================================================================================
# Function: demand
# Description: Provides a test helper for demand.
#
# Inputs:
#   sector              : Sector used by the test [str].
#   hour                : Hour used by the test [datetime].
#   count               : Count used by the test [int].
#   capacity            : Capacity used by the test [float].
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
def demand(sector, hour, count, capacity):
    start = datetime(2016, 7, 28, hour, 0)
    return Demand(
        sector_name=sector,
        window_start=start,
        window_end=start.replace(hour=hour + 1),
        demand=count,
        capacity=capacity,
    )

# ==============================================================================================
# Function: read
# Description: Provides a test helper for read.
#
# Inputs:
#   path                : Path to the input or output file [Path].
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
def read(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.reader(fh, delimiter=";"))

# ==============================================================================================
# Function: test_export_header_and_rows
# Description: Verifies export header and rows.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_export_header_and_rows(tmp_path):
    path = export_demand_csv(
        [demand("B", 11, 3, 5), demand("A", 10, 7, 5)], tmp_path / "d.csv"
    )
    rows = read(path)

    assert rows[0] == ["Sector", "WindowStart", "WindowEnd", "Demand", "Capacity", "Overload"]
    assert rows[1] == ["A", "2016-07-28 10:00:00", "2016-07-28 11:00:00", "7", "5", "YES"]
    assert rows[2] == ["B", "2016-07-28 11:00:00", "2016-07-28 12:00:00", "3", "5", "NO"]

# ==============================================================================================
# Function: test_equal_to_capacity_is_not_overload
# Description: Verifies equal to capacity is not overload.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_equal_to_capacity_is_not_overload(tmp_path):
    rows = read(export_demand_csv([demand("A", 10, 5, 5)], tmp_path / "d.csv"))
    assert rows[1][-1] == "NO"

# ==============================================================================================
# Function: test_only_overloads
# Description: Verifies only overloads.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_only_overloads(tmp_path):
    rows = read(
        export_demand_csv(
            [demand("A", 10, 7, 5), demand("A", 11, 1, 5)],
            tmp_path / "d.csv",
            only_overloads=True,
        )
    )
    assert len(rows) == 2 and rows[1][3] == "7"

# ==============================================================================================
# Function: test_fractional_capacity_format
# Description: Verifies fractional capacity format.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_fractional_capacity_format(tmp_path):
    rows = read(export_demand_csv([demand("A", 10, 1, 16.6666667)], tmp_path / "d.csv"))
    assert rows[1][4] == "16.67"

# ==============================================================================================
# Function: test_empty_export_only_header
# Description: Verifies empty export only header.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_empty_export_only_header(tmp_path):
    assert len(read(export_demand_csv([], tmp_path / "d.csv"))) == 1