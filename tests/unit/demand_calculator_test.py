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
    return DAY.replace(hour=hour, minute=minute, second=second)

# ==============================================================================================
# Function: entry
# Description: Provides a test helper for entry.
#
# Inputs:
#   sector              : Sector used by the test [str].
#   moment              : Moment used by the test [datetime].
#   flight              : Flight used by the test [int].
#   duration            : Duration used by the test [float].
#
# Outputs:
#   return              : Value produced by the helper [Entry].
# ==============================================================================================
def entry(sector: str, moment: datetime, flight: int = 1, duration: float = 60) -> Entry:
    return Entry(
        flight_identifier=flight,
        call_sign=f"F{flight}",
        sector_name=sector,
        entry_time=moment,
        exit_time=moment + timedelta(seconds=duration),
        duration_seconds=duration,
    )

# ==============================================================================================
# Function: by_start
# Description: Provides a test helper for by start.
#
# Inputs:
#   demands             : Demands used by the test [list[Demand]].
#
# Outputs:
#   return              : Value produced by the helper [dict[datetime, Demand]].
# ==============================================================================================
def by_start(demands: list[Demand]) -> dict[datetime, Demand]:
    return {d.window_start: d for d in demands}

# ==============================================================================================
# Function: test_no_entries_returns_empty
# Description: Verifies no entries returns empty.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_no_entries_returns_empty():
    assert calculate_demand([], {"A": 10}) == []

# ==============================================================================================
# Function: test_windows_start_at_midnight_and_slide_by_step
# Description: Verifies windows start at midnight and slide by step.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_windows_start_at_midnight_and_slide_by_step():
    entries = [entry("A", at(0, 25))]
    result = calculate_demand(entries, {"A": 10}, window_minutes=20, step_minutes=10)

    starts = [d.window_start for d in result]
    assert starts[0] == at(0, 0)
    assert all(b - a == timedelta(minutes=10) for a, b in zip(starts, starts[1:]))
    assert starts[-1] == at(0, 20)
    assert all(d.window_end - d.window_start == timedelta(minutes=20) for d in result)

# ==============================================================================================
# Function: test_half_open_window_boundaries
# Description: Verifies half open window boundaries.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_half_open_window_boundaries():
    entries = [
        entry("A", at(10, 0), flight=1),
        entry("A", at(10, 19, 59), flight=2),
        entry("A", at(10, 20), flight=3),
    ]
    windows = by_start(
        calculate_demand(entries, {"A": 10}, window_minutes=20, step_minutes=20)
    )

    assert windows[at(10, 0)].demand == 2
    assert windows[at(10, 20)].demand == 1

# ==============================================================================================
# Function: test_overlapping_windows_count_same_entry_several_times
# Description: Verifies overlapping windows count same entry several times.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_overlapping_windows_count_same_entry_several_times():
    entries = [entry("A", at(10, 12))]
    windows = by_start(
        calculate_demand(entries, {"A": 10}, window_minutes=20, step_minutes=5)
    )

    containing = [s for s, d in windows.items() if d.demand == 1]
    assert containing == [at(9, 55), at(10, 0), at(10, 5), at(10, 10)]

# ==============================================================================================
# Function: test_step_larger_than_window_skips_time
# Description: Verifies step larger than window skips time.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_step_larger_than_window_skips_time():
    entries = [entry("A", at(10, 0)), entry("A", at(10, 40))]
    windows = by_start(
        calculate_demand(entries, {"A": 10}, window_minutes=10, step_minutes=30)
    )

    assert windows[at(10, 0)].demand == 1
    assert windows[at(10, 30)].demand == 0
    assert sum(d.demand for d in windows.values()) == 1

# ==============================================================================================
# Function: test_aircraft_staying_inside_is_counted_only_on_entry
# Description: Verifies aircraft staying inside is counted only on entry.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_aircraft_staying_inside_is_counted_only_on_entry():
    entries = [
        entry("A", at(10, 5), flight=1, duration=3 * 3600),
        entry("A", at(12, 30), flight=2),
    ]
    result = calculate_demand(entries, {"A": 10}, window_minutes=60, step_minutes=60)

    assert by_start(result)[at(10, 0)].demand == 1
    assert by_start(result)[at(11, 0)].demand == 0
    assert by_start(result)[at(12, 0)].demand == 1

# ==============================================================================================
# Function: test_sectors_are_independent
# Description: Verifies sectors are independent.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_sectors_are_independent():
    entries = [entry("A", at(10, 5), 1), entry("B", at(10, 5), 2), entry("B", at(10, 6), 3)]
    result = calculate_demand(entries, {"A": 10, "B": 10}, window_minutes=60, step_minutes=60)

    a = [d for d in result if d.sector_name == "A" and d.window_start == at(10)][0]
    b = [d for d in result if d.sector_name == "B" and d.window_start == at(10)][0]
    assert (a.demand, b.demand) == (1, 2)

# ==============================================================================================
# Function: test_invalid_parameters
# Description: Verifies invalid parameters.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_invalid_parameters():
    with pytest.raises(ValueError):
        calculate_demand([entry("A", at(10))], {"A": 1}, window_minutes=0)
    with pytest.raises(ValueError):
        calculate_demand([entry("A", at(10))], {"A": 1}, step_minutes=-5)

# ==============================================================================================
# Function: test_only_windows_overlapping_active_intervals
# Description: Verifies only windows overlapping active intervals.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_only_windows_overlapping_active_intervals():
    entries = [entry("A", at(10, 30)), entry("A", at(12, 30))]
    intervals = {"A": [(at(10, 0), at(11, 0)), (at(12, 0), at(13, 0))]}

    result = calculate_demand(
        entries, {"A": 10}, intervals, window_minutes=30, step_minutes=30
    )
    starts = [d.window_start for d in result]

    assert starts == [at(10, 0), at(10, 30), at(12, 0), at(12, 30)]

# ==============================================================================================
# Function: test_window_overlapping_two_intervals_is_not_duplicated
# Description: Verifies window overlapping two intervals is not duplicated.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_window_overlapping_two_intervals_is_not_duplicated():
    entries = [entry("A", at(10, 50))]
    intervals = {"A": [(at(10, 0), at(10, 30)), (at(10, 40), at(11, 0))]}

    result = calculate_demand(
        entries, {"A": 10}, intervals, window_minutes=60, step_minutes=10
    )
    starts = [d.window_start for d in result]

    assert len(starts) == len(set(starts))

# ==============================================================================================
# Function: test_window_partially_overlapping_active_period_is_kept
# Description: Verifies window partially overlapping active period is kept.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_window_partially_overlapping_active_period_is_kept():
    entries = [entry("A", at(10, 55))]
    intervals = {"A": [(at(10, 50), at(11, 30))]}

    result = calculate_demand(
        entries, {"A": 10}, intervals, window_minutes=20, step_minutes=20
    )
    starts = [d.window_start for d in result]

    assert at(10, 40) in starts
    assert at(10, 20) not in starts

# ==============================================================================================
# Function: test_sector_not_in_active_intervals_is_ignored
# Description: Verifies sector not in active intervals is ignored.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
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

# ==============================================================================================
# Function: test_active_sector_without_entries_gets_zero_demand_windows
# Description: Verifies active sector without entries gets zero demand windows.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_active_sector_without_entries_gets_zero_demand_windows():
    entries = [entry("A", at(10, 5))]
    intervals = {"A": [(at(10), at(11))], "B": [(at(10), at(11))]}

    result = calculate_demand(
        entries, {"A": 10, "B": 10}, intervals, window_minutes=60, step_minutes=60
    )
    b = [d for d in result if d.sector_name == "B" and d.window_start == at(10)]

    assert len(b) == 1 and b[0].demand == 0

# ==============================================================================================
# Function: test_sector_without_capacity_is_omitted
# Description: Verifies sector without capacity is omitted.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_sector_without_capacity_is_omitted():
    entries = [entry("A", at(10, 5)), entry("NOCAP", at(10, 5))]

    result = calculate_demand(entries, {"A": 10}, window_minutes=60, step_minutes=60)

    assert {d.sector_name for d in result} == {"A"}
    assert sectors_without_capacity(entries, {"A": 10}) == ["NOCAP"]

# ==============================================================================================
# Function: test_capacity_is_scaled_to_window
# Description: Verifies capacity is scaled to window.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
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

# ==============================================================================================
# Function: test_overload_is_strictly_greater_than_capacity
# Description: Verifies overload is strictly greater than capacity.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_overload_is_strictly_greater_than_capacity():
    for count, expected in ((1, False), (2, False), (3, True)):
        entries = [entry("A", at(10, i), flight=i) for i in range(count)]
        result = calculate_demand(entries, {"A": 2}, window_minutes=60, step_minutes=60)
        window = by_start(result)[at(10)]

        assert window.demand == count
        assert window.overloaded is expected

# ==============================================================================================
# Function: test_find_overloads_sorted_by_excess
# Description: Verifies find overloads sorted by excess.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_find_overloads_sorted_by_excess():
    entries = (
        [entry("A", at(10, i), flight=i) for i in range(3)]
        + [entry("B", at(10, i), flight=100 + i) for i in range(5)]
    )
    result = calculate_demand(
        entries, {"A": 2, "B": 2, "C": 2}, window_minutes=60, step_minutes=60
    )
    overloads = find_overloads(result)

    assert [(d.sector_name, d.excess) for d in overloads] == [("B", 3), ("A", 1)]

# ==============================================================================================
# Function: test_no_overloads_returns_empty_list
# Description: Verifies no overloads returns empty list.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_no_overloads_returns_empty_list():
    entries = [entry("A", at(10, 5))]
    result = calculate_demand(entries, {"A": 5}, window_minutes=60, step_minutes=60)

    assert find_overloads(result) == []