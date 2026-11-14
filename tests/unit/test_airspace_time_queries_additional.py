"""Time-boundary regression tests for multi-ACC operational sector queries."""
from datetime import date, datetime, time
import pytest
from src.models.sectors import Airspace, Configuration, ElementarySector, OpeningPeriod

pytestmark = pytest.mark.unit
DAY = date(2016, 7, 28)


def moment(h, m=0):
    return datetime(2016, 7, 28, h, m)


@pytest.fixture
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


def test_end_exclusive_window_boundary(airspace):
    assert airspace.active_sector_names_between(moment(9), moment(10), 'A') == ['CORE']
    assert airspace.active_sector_names_between(moment(10, 59), moment(11), 'A') == ['CORE']
    assert airspace.active_sector_names_between(moment(11), moment(12), 'A') == ['HIGH']


def test_cross_centre_and_acc_filtered_lookups(airspace):
    assert airspace.active_sector_names_between(moment(10), moment(11, 30)) == ['CORE', 'HIGH']
    assert airspace.active_sector_names_between(moment(10), moment(11, 30), 'A') == ['CORE', 'HIGH']
    assert airspace.active_sector_names_between(moment(10), moment(11, 30), 'B') == ['CORE']


def test_reversed_and_zero_duration_windows(airspace):
    assert airspace.active_sector_names_between(moment(12), moment(10), 'A') == ['CORE', 'HIGH']
    assert airspace.active_sector_names_between(moment(10), moment(10), 'A') == ['CORE']
    assert airspace.active_sector_names_between(moment(14), moment(14), 'A') == []


def test_missing_configuration_and_sector_are_ignored(airspace):
    assert airspace.active_sector_names_between(moment(15), moment(16, 30), 'A') == []
    assert airspace.active_intervals_for_sector('MISSING', 'A') == []


def test_merging_overlapping_sector_intervals_across_accs(airspace):
    assert airspace.active_intervals_for_sector('CORE') == [(moment(9), moment(12))]
    assert airspace.active_intervals_for_sector('CORE', 'A') == [(moment(9), moment(11))]
    assert airspace.active_intervals_for_sector('CORE', 'B') == [(moment(10), moment(12))]
