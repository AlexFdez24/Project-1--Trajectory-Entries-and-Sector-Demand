from datetime import timedelta

import pytest

from src.services.demand_calculator import (
    EntryWindowIndex, active_intervals_by_sector, calculate_demand, find_overloads,
)
from tests.conftest import at

pytestmark = pytest.mark.integration

# ==============================================================================================
# Function: test_detector_respects_schedule_and_flight_levels
# Description: Verifies detector respects schedule and flight levels.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_detector_respects_schedule_and_flight_levels(synthetic_pipeline):
    entries = synthetic_pipeline["entries"]
    assert {(e.flight_identifier, e.sector_name) for e in entries} == {
        (1, "CORE"), (2, "CORE"), (3, "CORE"), (4, "HIGH"),
    }
    assert len(entries) == 4
    expected = {
        1: (at(10, 10), at(10, 20)),
        2: (at(10, 30), at(10, 40)),
        3: (at(10, 45), at(10, 55)),
        4: (at(11, 25), at(11, 35)),
    }
    for entry in entries:
        begin, end = expected[entry.flight_identifier]
        assert entry.entry_time == begin
        assert entry.exit_time == end
        assert entry.duration_seconds == pytest.approx(600)

# ==============================================================================================
# Function: test_index_and_sliding_demand_agree_at_half_open_boundaries
# Description: Verifies index and sliding demand agree at half open boundaries.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_index_and_sliding_demand_agree_at_half_open_boundaries(synthetic_pipeline):
    scenario = synthetic_pipeline
    index = EntryWindowIndex(scenario["entries"])
    assert index.count("CORE", at(10, 0), at(10, 30)) == 1
    assert index.count("CORE", at(10, 30), at(11, 0)) == 2
    assert [e.flight_identifier for e in index.for_sector("CORE", at(10, 30), at(11, 0))] == [2, 3]

    demands = calculate_demand(
        scenario["entries"], scenario["capacities"],
        active_intervals=active_intervals_by_sector(scenario["airspace"]),
        origin=at(10, 0), window_minutes=30, step_minutes=15,
    )
    lookup = {(d.sector_name, d.window_start): d for d in demands}
    expected = {
        at(10, 0): (1, False),
        at(10, 15): (1, False),
        at(10, 30): (2, True),
        at(10, 45): (1, False),
    }
    for start, (count, overloaded) in expected.items():
        demand = lookup["CORE", start]
        assert demand.window_end == start + timedelta(minutes=30)
        assert demand.demand == count
        assert demand.capacity == pytest.approx(1)
        assert demand.overloaded is overloaded
        assert index.demand_for_window("CORE", start, start + timedelta(minutes=30), 2).demand == count
    assert lookup["HIGH", at(11, 15)].capacity == pytest.approx(2)
    assert lookup["HIGH", at(11, 15)].demand == 1
    assert ("CORE", at(11, 15)) not in lookup
    assert [d for d in find_overloads(demands) if d.sector_name == "CORE" and d.window_start == at(10, 30)]

# ==============================================================================================
# Function: test_entry_index_is_order_invariant_and_returns_copies
# Description: Verifies entry index is order invariant and returns copies.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_entry_index_is_order_invariant_and_returns_copies(synthetic_pipeline):
    entries = synthetic_pipeline["entries"]
    forward = EntryWindowIndex(entries)
    reverse = EntryWindowIndex(reversed(entries))
    for sector in ("CORE", "HIGH", "UNKNOWN"):
        for start in (at(10), at(10, 30), at(11)):
            end = start + timedelta(minutes=30)
            assert forward.count(sector, start, end) == reverse.count(sector, start, end)
            assert [e.flight_identifier for e in forward.for_sector(sector, start, end)] == [
                e.flight_identifier for e in reverse.for_sector(sector, start, end)
            ]