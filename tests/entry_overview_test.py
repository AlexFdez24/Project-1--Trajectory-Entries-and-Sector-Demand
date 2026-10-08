from datetime import datetime, timedelta

from src.models.entry import Entry
from src.services.demand_calculator import EntryWindowIndex


def _entry(sector, minute, flight=1):
    at = datetime(2016, 7, 28, 10, 0) + timedelta(minutes=minute)
    return Entry(flight, "TEST", sector, at, at + timedelta(minutes=2), 120)


def test_entry_window_index_counts_half_open_intervals():
    index = EntryWindowIndex([
        _entry("A", 60, 4),
        _entry("B", 10, 3),
        _entry("A", 0, 1),
        _entry("A", 10, 2),
    ])
    begin = datetime(2016, 7, 28, 10)
    end = begin + timedelta(hours=1)
    assert index.count("A", begin, end) == 2
    assert index.count("B", begin, end) == 1
    assert index.count("X", begin, end) == 0
    assert [e.flight_identifier for e in index.for_sector("A", begin, end)] == [1, 2]
    assert index.for_sector("X", begin, end) == []


def test_window_demand_matches_original_calculator():
    from src.services.demand_calculator import calculate_demand

    entries = [
        _entry("A", 10, 1),
        _entry("A", 11, 2),
        _entry("B", 12, 3),
        _entry("A", 70, 4),
    ]
    index = EntryWindowIndex(entries)
    results = calculate_demand(
        entries, {"A": 12, "B": 6}, window_minutes=30, step_minutes=5
    )
    for result in results:
        same_window = index.demand_for_window(
            result.sector_name, result.window_start, result.window_end,
            12 if result.sector_name == "A" else 6,
        )
        assert same_window == result


def test_calendar_day_changes_entry_window_demand():
    entries = [
        _entry("A", 10, 1),
        _entry("A", 1440 + 10, 2),
        _entry("A", 1440 + 20, 3),
    ]
    index = EntryWindowIndex(entries)
    first = datetime(2016, 7, 28, 10, 0)
    second = first + timedelta(days=1)
    assert index.demand_for_window("A", first, first + timedelta(minutes=60), 12).demand == 1
    assert index.demand_for_window("A", second, second + timedelta(minutes=60), 12).demand == 2
    assert index.demand_for_window("A", second + timedelta(days=1),
                                   second + timedelta(days=1, hours=1), 12).demand == 0


def test_window_demand_scales_capacity():
    index = EntryWindowIndex([_entry("A", 10, 1)])
    start = datetime(2016, 7, 28, 10, 0)
    demand = index.demand_for_window("A", start, start + timedelta(minutes=20), 60)
    assert demand.demand == 1
    assert demand.capacity == 20


def test_cos_calendar_dates_cover_full_opening_scheme():
    from datetime import date
    from pathlib import Path

    from src.parsers.cos_parser import parse_cos

    path = Path(__file__).resolve().parents[1] / "data" / "OpeningScheme_1608.cos"
    scheme = parse_cos(path)
    assert min(record.date for record in scheme.records) == date(2016, 7, 21)
    assert max(record.date for record in scheme.records) == date(2016, 8, 17)
