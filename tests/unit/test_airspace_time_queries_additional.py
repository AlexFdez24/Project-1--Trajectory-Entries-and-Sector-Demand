from datetime import date, datetime, time
import pytest
from src.models.sectors import Airspace, Configuration, ElementarySector, OpeningPeriod

pytestmark = pytest.mark.unit
DAY = date(2016, 7, 28)

# ==============================================================================================
# Function: moment
# Description: Provides a test helper for moment.
#
# Inputs:
#   h                   : H used by the test [int].
#   m                   : M used by the test [int].
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
def moment(h, m=0):
    return datetime(2016, 7, 28, h, m)

@pytest.fixture

# ==============================================================================================
# Function: airspace
# Description: Provides a test helper for airspace.
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
def airspace():
    return Airspace(
        elementary_sectors={x: ElementarySector(x) for x in ('CORE', 'HIGH')},
        configurations={
            ('A', 'EARLY'): Configuration('A', 'EARLY', ['CORE']),
            ('A', 'LATE'): Configuration('A', 'LATE', ['HIGH']),
            ('B', 'OTHER'): Configuration('B', 'OTHER', ['CORE']),
        },
        opening_periods=[
            OpeningPeriod(DAY, 'A', 'EARLY', time(9), time(10, 59)),
            OpeningPeriod(DAY, 'A', 'LATE', time(11), time(12, 59)),
            OpeningPeriod(DAY, 'B', 'OTHER', time(10), time(11, 59)),
            OpeningPeriod(DAY, 'A', 'UNKNOWN', time(15), time(16)),
        ],
    )

# ==============================================================================================
# Function: test_end_exclusive_window_boundary
# Description: Verifies end exclusive window boundary.
#
# Inputs:
#   airspace            : Airspace model used by the test [Airspace].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_end_exclusive_window_boundary(airspace):
    assert airspace.active_sector_names_between(moment(9), moment(10), 'A') == ['CORE']
    assert airspace.active_sector_names_between(moment(10, 59), moment(11), 'A') == ['CORE']
    assert airspace.active_sector_names_between(moment(11), moment(12), 'A') == ['HIGH']

# ==============================================================================================
# Function: test_cross_centre_and_acc_filtered_lookups
# Description: Verifies cross centre and acc filtered lookups.
#
# Inputs:
#   airspace            : Airspace model used by the test [Airspace].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_cross_centre_and_acc_filtered_lookups(airspace):
    assert airspace.active_sector_names_between(moment(10), moment(11, 30)) == ['CORE', 'HIGH']
    assert airspace.active_sector_names_between(moment(10), moment(11, 30), 'A') == ['CORE', 'HIGH']
    assert airspace.active_sector_names_between(moment(10), moment(11, 30), 'B') == ['CORE']

# ==============================================================================================
# Function: test_reversed_and_zero_duration_windows
# Description: Verifies reversed and zero duration windows.
#
# Inputs:
#   airspace            : Airspace model used by the test [Airspace].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_reversed_and_zero_duration_windows(airspace):
    assert airspace.active_sector_names_between(moment(12), moment(10), 'A') == ['CORE', 'HIGH']
    assert airspace.active_sector_names_between(moment(10), moment(10), 'A') == ['CORE']
    assert airspace.active_sector_names_between(moment(14), moment(14), 'A') == []

# ==============================================================================================
# Function: test_missing_configuration_and_sector_are_ignored
# Description: Verifies missing configuration and sector are ignored.
#
# Inputs:
#   airspace            : Airspace model used by the test [Airspace].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_missing_configuration_and_sector_are_ignored(airspace):
    assert airspace.active_sector_names_between(moment(15), moment(16, 30), 'A') == []
    assert airspace.active_intervals_for_sector('MISSING', 'A') == []

# ==============================================================================================
# Function: test_merging_overlapping_sector_intervals_across_accs
# Description: Verifies merging overlapping sector intervals across accs.
#
# Inputs:
#   airspace            : Airspace model used by the test [Airspace].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_merging_overlapping_sector_intervals_across_accs(airspace):
    assert airspace.active_intervals_for_sector('CORE') == [(moment(9), moment(12))]
    assert airspace.active_intervals_for_sector('CORE', 'A') == [(moment(9), moment(11))]
    assert airspace.active_intervals_for_sector('CORE', 'B') == [(moment(10), moment(12))]