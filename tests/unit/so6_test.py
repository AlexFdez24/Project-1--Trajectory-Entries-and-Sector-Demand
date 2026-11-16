import pytest
from pathlib import Path

from datetime import date, time

from src.parsers.so6_parser import (
    parse_so6,
    parse_so6_segments,
)

SO6_LINE_1 = (
    "LEMD_!AACi LEMD UUEE B738 "
    "214700 214738 "
    "0 35 0 AFL2605 "
    "160727 160727 "
    "2428.333333 -213.650000 "
    "2429.883333 -213.433333 "
    "198987656 1 "
    "1.558735 0"
)

SO6_LINE_2 = (
    "!AACi_!AACj LEMD UUEE B738 "
    "214738 214934 "
    "35 90 0 AFL2605 "
    "160727 160727 "
    "2429.883333 -213.433333 "
    "2437.083333 -212.450000 "
    "198987656 2 "
    "7.238656 0"
)

SO6_SECOND_FLIGHT = (
    "LEBL_!AADm LEBL UUEE B738 "
    "224400 224528 "
    "0 35 0 AFL2513 "
    "160727 160727 "
    "2477.816667 124.700000 "
    "2477.416667 129.800000 "
    "198988190 1 "
    "3.852643 0"
)

# ==============================================================================================
# Function: test_parse_so6_all_20_fields
# Description: Verifies parse so6 all 20 fields.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_so6_all_20_fields(tmp_path):
    file_path = tmp_path / "test.so6"
    file_path.write_text(SO6_LINE_1 + "\n")

    segments = parse_so6_segments(file_path)

    assert len(segments) == 1

    segment = segments[0]

    assert segment.segment_identifier == "LEMD_!AACi"
    assert segment.origin == "LEMD"
    assert segment.destination == "UUEE"
    assert segment.aircraft_type == "B738"
    assert segment.time_begin == time(21, 47, 0)
    assert segment.time_end == time(21, 47, 38)
    assert segment.fl_begin == 0
    assert segment.fl_end == 35
    assert segment.status == 0
    assert segment.call_sign == "AFL2605"
    assert segment.date_begin == date(2016, 7, 27)
    assert segment.date_end == date(2016, 7, 27)
    assert segment.lat_begin == pytest.approx(2428.333333)
    assert segment.lon_begin == pytest.approx(-213.650000)
    assert segment.lat_end == pytest.approx(2429.883333)
    assert segment.lon_end == pytest.approx(-213.433333)
    assert segment.flight_identifier == 198987656
    assert segment.sequence == 1
    assert segment.segment_length == pytest.approx(1.558735)
    assert segment.segment_parity_colour == 0

# ==============================================================================================
# Function: test_parse_multiple_so6_segments
# Description: Verifies parse multiple so6 segments.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_multiple_so6_segments(tmp_path):
    file_path = tmp_path / "test.so6"

    file_path.write_text(
        SO6_LINE_1 + "\n" + SO6_LINE_2 + "\n"
    )

    segments = parse_so6_segments(file_path)

    assert len(segments) == 2
    assert segments[0].sequence == 1
    assert segments[1].sequence == 2
    assert (
        segments[0].flight_identifier
        == segments[1].flight_identifier
    )

# ==============================================================================================
# Function: test_so6_groups_segments_by_flight
# Description: Verifies so6 groups segments by flight.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_so6_groups_segments_by_flight(tmp_path):
    file_path = tmp_path / "test.so6"

    file_path.write_text(
        SO6_LINE_2
        + "\n"
        + SO6_SECOND_FLIGHT
        + "\n"
        + SO6_LINE_1
        + "\n"
    )

    trajectories = parse_so6(file_path)

    assert len(trajectories) == 2

    trajectories_by_id = {
        trajectory.flight_identifier: trajectory
        for trajectory in trajectories
    }

    first_flight = trajectories_by_id[198987656]

    assert len(first_flight.segments) == 2

    assert [
        segment.sequence
        for segment in first_flight.segments
    ] == [1, 2]

    second_flight = trajectories_by_id[198988190]

    assert len(second_flight.segments) == 1
    assert second_flight.segments[0].sequence == 1

# ==============================================================================================
# Function: test_so6_requires_exactly_20_fields
# Description: Verifies so6 requires exactly 20 fields.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_so6_requires_exactly_20_fields(tmp_path):
    file_path = tmp_path / "invalid.so6"

    invalid_line = " ".join(
        SO6_LINE_1.split()[:-1]
    )

    assert len(invalid_line.split()) == 19

    file_path.write_text(
        invalid_line + "\n"
    )

    with pytest.raises(ValueError):
        parse_so6_segments(file_path)

# ==============================================================================================
# Function: test_so6_keeps_coordinates_in_minutes
# Description: Verifies so6 keeps coordinates in minutes.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_so6_keeps_coordinates_in_minutes(tmp_path):
    file_path = tmp_path / "test.so6"

    file_path.write_text(
        SO6_LINE_1 + "\n"
    )

    segment = parse_so6_segments(file_path)[0]

    assert segment.lat_begin == pytest.approx(
        2428.333333
    )

    assert segment.lon_begin == pytest.approx(
        -213.650000
    )

# ==============================================================================================
# Function: test_parse_so6_on_real_project_file
# Description: Verifies parse so6 on real project file.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_so6_on_real_project_file():
    real_file = Path("data/20160728Initial_initial.so6")

    if not real_file.exists():
        pytest.skip("20160728Initial_initial.so6 no está en data/")

    segments = parse_so6_segments(real_file)

    assert len(segments) > 0

    for segment in segments:
        assert segment.segment_identifier
        assert segment.origin
        assert segment.destination
        assert segment.aircraft_type

        assert segment.time_begin is not None
        assert segment.time_end is not None

        assert isinstance(segment.fl_begin, int)
        assert isinstance(segment.fl_end, int)

        assert segment.status in (0, 1, 2)

        assert segment.call_sign

        assert segment.date_begin is not None
        assert segment.date_end is not None

        assert isinstance(segment.lat_begin, float)
        assert isinstance(segment.lon_begin, float)
        assert isinstance(segment.lat_end, float)
        assert isinstance(segment.lon_end, float)

        assert isinstance(segment.flight_identifier, int)
        assert segment.sequence >= 1

        assert isinstance(segment.segment_length, float)
        assert segment.segment_length >= 0

        assert isinstance(segment.segment_parity_colour, int)
        assert 0 <= segment.segment_parity_colour <= 9