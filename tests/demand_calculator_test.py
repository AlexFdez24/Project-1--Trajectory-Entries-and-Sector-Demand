from datetime import datetime, timedelta

import pytest

from src.models.demand import Demand
from src.models.entry import Entry
from src.services.demand_calculator import (
    calculate_demand,
    find_overloads,
    scaled_capacity,
    sectors_without_capacity,
)

DAY = datetime(2016, 7, 28)


def at(hour: int, minute: int = 0, second: int = 0) -> datetime:
    return DAY.replace(hour=hour, minute=minute, second=second)


def entry(sector: str, moment: datetime, flight: int = 1, duration: float = 60) -> Entry:
    return Entry(
        flight_identifier=flight,
        call_sign=f"F{flight}",
        sector_name=sector,
        entry_time=moment,
        exit_time=moment + timedelta(seconds=duration),
        duration_seconds=duration,
    )


def by_start(demands: list[Demand]) -> dict[datetime, Demand]:
    return {d.window_start: d for d in demands}


# ---------------------------------------------------------------------------
# Windows and counting
# ---------------------------------------------------------------------------

def test_no_entries_returns_empty():
    assert calculate_demand([], {"A": 10}) == []


def test_windows_start_at_midnight_and_slide_by_step():
    entries = [entry("A", at(0, 25))]
    result = calculate_demand(entries, {"A": 10}, window_minutes=20, step_minutes=10)

    starts = [d.window_start for d in result]
    assert starts[0] == at(0, 0)
    assert all(b - a == timedelta(minutes=10) for a, b in zip(starts, starts[1:]))
    # last window is the last one that can contain the entry (00:20-00:40)
    assert starts[-1] == at(0, 20)
    assert all(d.window_end - d.window_start == timedelta(minutes=20) for d in result)


def test_half_open_window_boundaries():
    entries = [
        entry("A", at(10, 0), flight=1),   # exactly at the start -> counted
        entry("A", at(10, 19, 59), flight=2),
        entry("A", at(10, 20), flight=3),  # exactly at the end -> NOT counted
    ]
    windows = by_start(
        calculate_demand(entries, {"A": 10}, window_minutes=20, step_minutes=20)
    )

    assert windows[at(10, 0)].demand == 2
    assert windows[at(10, 20)].demand == 1


def test_overlapping_windows_count_same_entry_several_times():
    entries = [entry("A", at(10, 12))]
    windows = by_start(
        calculate_demand(entries, {"A": 10}, window_minutes=20, step_minutes=5)
    )

    containing = [s for s, d in windows.items() if d.demand == 1]
    # 20 min windows starting 09:55, 10:00, 10:05, 10:10 contain 10:12
    assert containing == [at(9, 55), at(10, 0), at(10, 5), at(10, 10)]


def test_step_larger_than_window_skips_time():
    entries = [entry("A", at(10, 0)), entry("A", at(10, 40))]
    windows = by_start(
        calculate_demand(entries, {"A": 10}, window_minutes=10, step_minutes=30)
    )

    assert windows[at(10, 0)].demand == 1
    # 10:40 falls in the gap between [10:30,10:40) and [11:00,11:10)
    assert windows[at(10, 30)].demand == 0
    assert sum(d.demand for d in windows.values()) == 1


def test_aircraft_staying_inside_is_counted_only_on_entry():
    # Entered at 10:05 and stays for 3 hours: only the entry counts.
    # (a later entry of another flight keeps the 11:00 window in the output)
    entries = [
        entry("A", at(10, 5), flight=1, duration=3 * 3600),
        entry("A", at(12, 30), flight=2),
    ]
    result = calculate_demand(entries, {"A": 10}, window_minutes=60, step_minutes=60)

    assert by_start(result)[at(10, 0)].demand == 1
    assert by_start(result)[at(11, 0)].demand == 0
    assert by_start(result)[at(12, 0)].demand == 1


def test_sectors_are_independent():
    entries = [entry("A", at(10, 5), 1), entry("B", at(10, 5), 2), entry("B", at(10, 6), 3)]
    result = calculate_demand(entries, {"A": 10, "B": 10}, window_minutes=60, step_minutes=60)

    a = [d for d in result if d.sector_name == "A" and d.window_start == at(10)][0]
    b = [d for d in result if d.sector_name == "B" and d.window_start == at(10)][0]
    assert (a.demand, b.demand) == (1, 2)


def test_invalid_parameters():
    with pytest.raises(ValueError):
        calculate_demand([entry("A", at(10))], {"A": 1}, window_minutes=0)
    with pytest.raises(ValueError):
        calculate_demand([entry("A", at(10))], {"A": 1}, step_minutes=-5)


# ---------------------------------------------------------------------------
# Opening scheme
# ---------------------------------------------------------------------------

def test_only_windows_overlapping_active_intervals():
    entries = [entry("A", at(10, 30)), entry("A", at(12, 30))]
    intervals = {"A": [(at(10, 0), at(11, 0)), (at(12, 0), at(13, 0))]}

    result = calculate_demand(
        entries, {"A": 10}, intervals, window_minutes=30, step_minutes=30
    )
    starts = [d.window_start for d in result]

    # nothing between 11:00 and 12:00, nothing after 12:30 (last entry)
    assert starts == [at(10, 0), at(10, 30), at(12, 0), at(12, 30)]


def test_window_overlapping_two_intervals_is_not_duplicated():
    entries = [entry("A", at(10, 50))]
    intervals = {"A": [(at(10, 0), at(10, 30)), (at(10, 40), at(11, 0))]}

    result = calculate_demand(
        entries, {"A": 10}, intervals, window_minutes=60, step_minutes=10
    )
    starts = [d.window_start for d in result]

    assert len(starts) == len(set(starts))


def test_window_partially_overlapping_active_period_is_kept():
    entries = [entry("A", at(10, 55))]
    intervals = {"A": [(at(10, 50), at(11, 30))]}

    result = calculate_demand(
        entries, {"A": 10}, intervals, window_minutes=20, step_minutes=20
    )
    starts = [d.window_start for d in result]

    # 10:40-11:00 overlaps 10:50 ; 10:20-10:40 does not
    assert at(10, 40) in starts
    assert at(10, 20) not in starts


def test_sector_not_in_active_intervals_is_ignored():
    entries = [entry("A", at(10, 5)), entry("B", at(10, 5))]
    result = calculate_demand(
        entries,
        {"A": 10, "B": 10},
        {"A": [(at(10), at(11))]},
        window_minutes=60,
        step_minutes=60,
    )

    assert {d.sector_name for d in result} == {"A"}


def test_active_sector_without_entries_gets_zero_demand_windows():
    entries = [entry("A", at(10, 5))]
    intervals = {"A": [(at(10), at(11))], "B": [(at(10), at(11))]}

    result = calculate_demand(
        entries, {"A": 10, "B": 10}, intervals, window_minutes=60, step_minutes=60
    )
    b = [d for d in result if d.sector_name == "B" and d.window_start == at(10)]

    assert len(b) == 1 and b[0].demand == 0


# ---------------------------------------------------------------------------
# Capacity and overloads
# ---------------------------------------------------------------------------

def test_sector_without_capacity_is_omitted():
    entries = [entry("A", at(10, 5)), entry("NOCAP", at(10, 5))]

    result = calculate_demand(entries, {"A": 10}, window_minutes=60, step_minutes=60)

    assert {d.sector_name for d in result} == {"A"}
    assert sectors_without_capacity(entries, {"A": 10}) == ["NOCAP"]


def test_capacity_is_scaled_to_window():
    assert scaled_capacity(30, 60) == 30
    assert scaled_capacity(30, 20) == 10
    assert scaled_capacity(30, 20, scale_to_window=False) == 30

    entries = [entry("A", at(10, 5))]
    scaled = calculate_demand(entries, {"A": 30}, window_minutes=20, step_minutes=20)
    raw = calculate_demand(
        entries, {"A": 30}, window_minutes=20, step_minutes=20, scale_capacity=False
    )

    assert scaled[0].capacity == 10
    assert raw[0].capacity == 30


def test_overload_is_strictly_greater_than_capacity():
    # capacity 2/h, window 60: 1 -> OK, 2 -> OK (equal), 3 -> OVERLOAD
    for count, expected in ((1, False), (2, False), (3, True)):
        entries = [entry("A", at(10, i), flight=i) for i in range(count)]
        result = calculate_demand(entries, {"A": 2}, window_minutes=60, step_minutes=60)
        window = by_start(result)[at(10)]

        assert window.demand == count
        assert window.overloaded is expected


def test_find_overloads_sorted_by_excess():
    entries = (
        [entry("A", at(10, i), flight=i) for i in range(3)]          # excess 1
        + [entry("B", at(10, i), flight=100 + i) for i in range(5)]  # excess 3
    )
    result = calculate_demand(
        entries, {"A": 2, "B": 2, "C": 2}, window_minutes=60, step_minutes=60
    )
    overloads = find_overloads(result)

    assert [(d.sector_name, d.excess) for d in overloads] == [("B", 3), ("A", 1)]


def test_no_overloads_returns_empty_list():
    entries = [entry("A", at(10, 5))]
    result = calculate_demand(entries, {"A": 5}, window_minutes=60, step_minutes=60)

    assert find_overloads(result) == []
