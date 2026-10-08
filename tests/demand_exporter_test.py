import csv
from datetime import datetime

from src.models.demand import Demand
from src.services.demand_exporter import export_demand_csv


def demand(sector, hour, count, capacity):
    start = datetime(2016, 7, 28, hour, 0)
    return Demand(
        sector_name=sector,
        window_start=start,
        window_end=start.replace(hour=hour + 1),
        demand=count,
        capacity=capacity,
    )


def read(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.reader(fh, delimiter=";"))


def test_export_header_and_rows(tmp_path):
    path = export_demand_csv(
        [demand("B", 11, 3, 5), demand("A", 10, 7, 5)], tmp_path / "d.csv"
    )
    rows = read(path)

    assert rows[0] == ["Sector", "WindowStart", "WindowEnd", "Demand", "Capacity", "Overload"]
    # sorted by sector then window
    assert rows[1] == ["A", "2016-07-28 10:00:00", "2016-07-28 11:00:00", "7", "5", "YES"]
    assert rows[2] == ["B", "2016-07-28 11:00:00", "2016-07-28 12:00:00", "3", "5", "NO"]


def test_equal_to_capacity_is_not_overload(tmp_path):
    rows = read(export_demand_csv([demand("A", 10, 5, 5)], tmp_path / "d.csv"))
    assert rows[1][-1] == "NO"


def test_only_overloads(tmp_path):
    rows = read(
        export_demand_csv(
            [demand("A", 10, 7, 5), demand("A", 11, 1, 5)],
            tmp_path / "d.csv",
            only_overloads=True,
        )
    )
    assert len(rows) == 2 and rows[1][3] == "7"


def test_fractional_capacity_format(tmp_path):
    rows = read(export_demand_csv([demand("A", 10, 1, 16.6666667)], tmp_path / "d.csv"))
    assert rows[1][4] == "16.67"


def test_empty_export_only_header(tmp_path):
    assert len(read(export_demand_csv([], tmp_path / "d.csv"))) == 1
