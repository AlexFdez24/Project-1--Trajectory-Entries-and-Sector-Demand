from datetime import date

import pytest

from src.parsers.accs_parser import parse_accs
from src.parsers.cfg_parser import parse_cfg
from src.parsers.cos_parser import parse_cos
from src.parsers.so6_parser import parse_so6, parse_so6_segments
from src.services.airspace_builder import load_airspace
from tests.conftest import at

pytestmark = pytest.mark.integration

# ==============================================================================================
# Function: test_all_input_formats_are_linked_into_airspace
# Description: Verifies all input formats are linked into airspace.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_all_input_formats_are_linked_into_airspace(synthetic_pipeline):
    scenario = synthetic_pipeline
    airspace = scenario["airspace"]
    assert set(airspace.elementary_sectors) == {"CORE", "HIGH"}
    assert set(airspace.collapsed_sectors) == {"MERGED"}
    assert airspace.unresolved_names == []
    assert set(airspace.configurations) == {("TESTACC", "MAIN"), ("TESTACC", "LATER")}
    assert len(airspace.opening_periods) == 2
    assert airspace.operational_sector("MERGED").is_collapsed is True
    assert {volume.airblock_name for volume in airspace.operational_sector("CORE").volumes} == {"BLOCK"}

# ==============================================================================================
# Function: test_airspace_changes_configuration_at_exact_boundary
# Description: Verifies airspace changes configuration at exact boundary.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_airspace_changes_configuration_at_exact_boundary(synthetic_pipeline):
    airspace = synthetic_pipeline["airspace"]
    assert {s.name for s in airspace.active_sectors(at(10, 59, 59), "TESTACC")} == {"CORE", "HIGH"}
    assert {s.name for s in airspace.active_sectors(at(11, 0), "TESTACC")} == {"HIGH"}
    assert airspace.active_configuration("TESTACC", at(9, 0)).name == "MAIN"
    assert airspace.active_configuration("TESTACC", at(13, 0)) is None

# ==============================================================================================
# Function: test_acc_filter_is_applied_to_configuration_and_schedule
# Description: Verifies acc filter is applied to configuration and schedule.
#
# Inputs:
#   synthetic_files     : Synthetic files used by the test [dict[str, Path]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_acc_filter_is_applied_to_configuration_and_schedule(synthetic_files):
    paths = synthetic_files
    assert parse_accs(paths["ACCS"]) == ["TESTACC"]
    unfiltered = load_airspace(paths["ARE"], paths["SLS"], paths["SPC"], paths["CFG"], paths["COS"])
    filtered = load_airspace(
        paths["ARE"], paths["SLS"], paths["SPC"], paths["CFG"], paths["COS"],
        acc_filter=parse_accs(paths["ACCS"]),
    )
    assert ("OTHERACC", "OUTSIDE") in unfiltered.configurations
    assert ("OTHERACC", "OUTSIDE") not in filtered.configurations
    assert not any(period.acc_name == "OTHERACC" for period in filtered.opening_periods)

# ==============================================================================================
# Function: test_so6_parser_groups_six_flights_with_all_original_fields
# Description: Verifies so6 parser groups six flights with all original fields.
#
# Inputs:
#   synthetic_files     : Synthetic files used by the test [dict[str, Path]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_so6_parser_groups_six_flights_with_all_original_fields(synthetic_files):
    path = synthetic_files["SO6"]
    trajectories = parse_so6(path)
    segments = parse_so6_segments(path)
    assert len(trajectories) == len(segments) == 6
    assert {flight.flight_identifier for flight in trajectories} == {1, 2, 3, 4, 5, 6}
    assert all(len(flight.segments) == 1 for flight in trajectories)
    assert segments[0].date_begin == date(2016, 7, 28)
    assert segments[0].lat_begin == 5
    assert segments[0].lon_begin == -10
    assert segments[0].fl_begin == 300

# ==============================================================================================
# Function: test_format_error_propagates_without_fabricating_airspace
# Description: Verifies format error propagates without fabricating airspace.
#
# Inputs:
#   synthetic_files     : Synthetic files used by the test [dict[str, Path]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_format_error_propagates_without_fabricating_airspace(synthetic_files):
    paths = synthetic_files
    paths["SLS"].write_text("invalid\n", encoding="utf-8")
    with pytest.raises(ValueError, match="SLS|line|record|fields"):
        load_airspace(paths["ARE"], paths["SLS"], paths["SPC"], paths["CFG"], paths["COS"])

# ==============================================================================================
# Function: test_configuration_references_are_consistent
# Description: Verifies configuration references are consistent.
#
# Inputs:
#   synthetic_files     : Synthetic files used by the test [dict[str, Path]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_configuration_references_are_consistent(synthetic_files):
    cfg = parse_cfg(synthetic_files["CFG"])
    cos = parse_cos(synthetic_files["COS"])
    names = {(rec.acc_name, rec.configuration_name) for rec in cfg.records}
    assert all((rec.acc_name, rec.configuration_name) in names for rec in cos.records)