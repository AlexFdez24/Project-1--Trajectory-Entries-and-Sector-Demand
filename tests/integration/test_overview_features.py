from datetime import timedelta

import pytest

from src.services.analysis_features import (
    classify_exit_reason, configuration_changes, find_daily_hotspots,
    flight_inspector_display_sector, position_at, relevant_segments,
)
from src.services.demand_calculator import EntryWindowIndex
from src.services.demand_exporter import collect_overview_demand_rows
from tests.conftest import DAY, at

pytestmark = pytest.mark.integration

# ==============================================================================================
# Function: test_overview_includes_only_active_sectors_at_selected_flight_level
# Description: Verifies overview includes only active sectors at selected flight level.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_overview_includes_only_active_sectors_at_selected_flight_level(synthetic_pipeline):
    data = synthetic_pipeline
    samples = [at(10, 0), at(10, 30), at(11, 15)]
    index = EntryWindowIndex(data["entries"])
    core = collect_overview_demand_rows(
        data["airspace"], index, data["capacities"], samples, 30,
        centre="TESTACC", flight_level=300,
    )
    assert [(r.sector, r.start, r.entries, r.capacity) for r in core] == [
        ("CORE", at(10, 0), 1, 1),
        ("CORE", at(10, 30), 2, 1),
    ]
    high = collect_overview_demand_rows(
        data["airspace"], index, data["capacities"], samples, 30,
        centre="TESTACC", flight_level=450,
    )
    assert [(r.sector, r.start, r.entries, r.capacity) for r in high] == [
        ("HIGH", at(10, 0), 0, 2),
        ("HIGH", at(10, 30), 0, 2),
        ("HIGH", at(11, 15), 1, 2),
    ]

# ==============================================================================================
# Function: test_overview_acc_filter_and_empty_selection
# Description: Verifies overview acc filter and empty selection.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_overview_acc_filter_and_empty_selection(synthetic_pipeline):
    data = synthetic_pipeline
    rows = collect_overview_demand_rows(
        data["airspace"], EntryWindowIndex(data["entries"]), data["capacities"],
        [at(10, 30)], 30, centre="UNKNOWN", flight_level=300,
    )
    assert rows == []

# ==============================================================================================
# Function: test_configuration_events_follow_real_cos_timestamps_not_sampling
# Description: Verifies configuration events follow real cos timestamps not sampling.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_configuration_events_follow_real_cos_timestamps_not_sampling(synthetic_pipeline):
    airspace = synthetic_pipeline["airspace"]
    events = configuration_changes(airspace, DAY, centre="TESTACC", flight_level=300)
    assert [(e.minute, e.added, e.removed) for e in events] == [
        (9 * 60, ("CORE",), ()),
        (11 * 60, (), ("CORE",)),
    ]
    at_high = configuration_changes(airspace, DAY, centre="TESTACC", flight_level=450)
    assert not any(e.minute == 11 * 60 for e in at_high)
    assert any(e.minute == 9 * 60 for e in at_high)

# ==============================================================================================
# Function: test_hotspots_rank_and_match_overview_window
# Description: Verifies hotspots rank and match overview window.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_hotspots_rank_and_match_overview_window(synthetic_pipeline):
    data = synthetic_pipeline
    index = EntryWindowIndex(data["entries"])
    hotspots = find_daily_hotspots(
        data["airspace"], index, data["capacities"],
        DAY, window_minutes=30, step_minutes=15, centre="TESTACC",
        flight_level=300, limit=10,
    )
    assert hotspots
    assert (hotspots[0].sector, hotspots[0].start, hotspots[0].entries) == (
        "CORE", at(10, 30), 2,
    )
    assert hotspots[0].capacity == pytest.approx(1)
    rows = collect_overview_demand_rows(
        data["airspace"], index, data["capacities"], [at(10, 30)], 30,
        centre="TESTACC", flight_level=300,
    )
    assert len(rows) == 1
    assert (rows[0].entries, rows[0].capacity) == (hotspots[0].entries, hotspots[0].capacity)
    assert rows[0].overloaded is True

# ==============================================================================================
# Function: test_flight_inspector_uses_interpolated_positions_and_detected_exit
# Description: Verifies flight inspector uses interpolated positions and detected exit.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_flight_inspector_uses_interpolated_positions_and_detected_exit(synthetic_pipeline):
    data = synthetic_pipeline
    entry = next(e for e in data["entries"] if e.flight_identifier == 1)
    trajectory = next(t for t in data["trajectories"] if t.flight_identifier == 1)
    sector = data["airspace"].operational_sector("CORE")
    p_entry = position_at(trajectory, entry.entry_time)
    p_exit = position_at(trajectory, entry.exit_time)
    assert p_entry is not None and p_exit is not None
    assert p_entry.longitude == pytest.approx(0)
    assert p_exit.longitude == pytest.approx(10)
    assert p_entry.flight_level == p_exit.flight_level == 300
    assert classify_exit_reason(entry, trajectory, sector, data["airspace"]).kind == "boundary_exit"
    selected = flight_inspector_display_sector(sector, p_entry, p_exit)
    assert selected is not None and not selected.footprint.is_empty
    assert relevant_segments(trajectory, entry) == trajectory.segments

# ==============================================================================================
# Function: test_flight_inspector_unknown_time_has_no_position
# Description: Verifies flight inspector unknown time has no position.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_flight_inspector_unknown_time_has_no_position(synthetic_pipeline):
    trajectory = synthetic_pipeline["trajectories"][0]
    assert position_at(trajectory, at(8, 0)) is None
    assert position_at(trajectory, at(14, 0)) is None