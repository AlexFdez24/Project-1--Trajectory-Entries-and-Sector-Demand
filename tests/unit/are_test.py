import pytest
from pathlib import Path

from src.parsers.are_parser import parse_are
from src.models.inputData import AirspacePoint


ARE_CONTENT = """14 2799 925 0 0 660 0 0 0 0 0 0 0 0 LJ
2799 925
2792 932
2797 943
2785.91 954.62
2780 942
2774 947
2781 957
2784 964
2784 975
2784 977
2790 974
2794 982
2790 992
2799 925
"""

# ==============================================================================================
# Function: test_parse_are
# Description: Verifies parse are.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_are(tmp_path):
    file_path = tmp_path / "test.are"
    file_path.write_text(ARE_CONTENT)

    airblocks = parse_are(file_path)

    assert len(airblocks) == 1

    airblock = airblocks[0]

    assert airblock.number_of_points == 14
    assert airblock.label_latitude == 2799
    assert airblock.label_longitude == 925
    assert airblock.flights == 0
    assert airblock.bottom_level == 0
    assert airblock.top_level == 660
    assert airblock.surface == 0
    assert airblock.sector_num == 0
    assert airblock.flight_time == 0
    assert airblock.traffic_density == 0
    assert airblock.x_mileage == 0
    assert airblock.route_extension == 0
    assert airblock.value_1 == 0
    assert airblock.value_2 == 0
    assert airblock.name == "LJ"

    assert len(airblock.points) == 14

    expected_points = [
        AirspacePoint(2799, 925),
        AirspacePoint(2792, 932),
        AirspacePoint(2797, 943),
        AirspacePoint(2785.91, 954.62),
        AirspacePoint(2780, 942),
        AirspacePoint(2774, 947),
        AirspacePoint(2781, 957),
        AirspacePoint(2784, 964),
        AirspacePoint(2784, 975),
        AirspacePoint(2784, 977),
        AirspacePoint(2790, 974),
        AirspacePoint(2794, 982),
        AirspacePoint(2790, 992),
        AirspacePoint(2799, 925),
    ]

    assert airblock.points == expected_points

# ==============================================================================================
# Function: test_are_multiple_airblocks
# Description: Verifies are multiple airblocks.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_are_multiple_airblocks(tmp_path):
    content = """4 100 200 0 100 200 0 0 0 0 0 0 0 0 A1
0 0
0 10
10 10
0 0
4 300 400 0 200 300 0 0 0 0 0 0 0 0 A2
20 20
20 30
30 30
20 20
"""

    file_path = tmp_path / "multiple.are"
    file_path.write_text(content)

    airblocks = parse_are(file_path)

    assert len(airblocks) == 2
    assert airblocks[0].name == "A1"
    assert airblocks[1].name == "A2"
    assert airblocks[0].bottom_level == 100
    assert airblocks[1].bottom_level == 200

# ==============================================================================================
# Function: test_are_invalid_header
# Description: Verifies are invalid header.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_are_invalid_header(tmp_path):
    file_path = tmp_path / "invalid.are"
    file_path.write_text("14 2799 925 0 0 660\n")

    with pytest.raises(ValueError):
        parse_are(file_path)

# ==============================================================================================
# Function: test_are_missing_points
# Description: Verifies are missing points.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_are_missing_points(tmp_path):
    file_path = tmp_path / "invalid.are"

    file_path.write_text(
        """4 100 200 0 0 660 0 0 0 0 0 0 0 0 TEST
0 0
0 10
"""
    )

    with pytest.raises(ValueError):
        parse_are(file_path)

# ==============================================================================================
# Function: test_parse_are_on_real_project_file
# Description: Verifies parse are on real project file.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_are_on_real_project_file():
    real_file = Path("data/sectors_1608.are")

    if not real_file.exists():
        pytest.skip("sectors_1608.are no está en data/")

    airblocks = parse_are(real_file)

    assert len(airblocks) > 0

    for airblock in airblocks:
        assert airblock.name
        assert airblock.number_of_points > 0
        assert len(airblock.points) == airblock.number_of_points

        assert airblock.bottom_level is not None
        assert airblock.top_level is not None

        assert all(
            isinstance(point.latitude, float)
            and isinstance(point.longitude, float)
            for point in airblock.points
        )