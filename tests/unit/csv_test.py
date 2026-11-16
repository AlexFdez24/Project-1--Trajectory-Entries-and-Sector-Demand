import pytest
from pathlib import Path

from src.parsers.csv_parser import read_capacities_from_csv
from src.models.capacity import Capacity

# ==============================================================================================
# Function: test_read_real_csv_file
# Description: Verifies read real csv file.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_read_real_csv_file():
    real_file = Path("data/capacity_sector_level.csv")

    if not real_file.exists():
        pytest.skip("capacity_sector_level.csv no está en data/")

    valid_capacities, invalid_records = read_capacities_from_csv(
        str(real_file)
    )

    assert len(valid_capacities) > 0

    assert isinstance(invalid_records, list)

    for capacity in valid_capacities:
        assert isinstance(capacity, Capacity)
        assert capacity.sector_name
        assert isinstance(capacity.sector_name, str)

        assert isinstance(capacity.hourly_capacity, int)
        assert capacity.hourly_capacity >= 0

# ==============================================================================================
# Function: _write
# Description: Provides a test helper for write.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#   text                : Text used by the test [str].
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
def _write(tmp_path, text):
    path = tmp_path / "cap.csv"
    path.write_text(text, encoding="utf-8")
    return str(path)

# ==============================================================================================
# Function: test_zero_negative_empty_and_malformed_are_invalid
# Description: Verifies zero negative empty and malformed are invalid.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_zero_negative_empty_and_malformed_are_invalid(tmp_path):
    path = _write(
        tmp_path,
        "Sector;Capacity\n"
        "OK1;12\n"
        "ZERO;0\n"
        "NEG;-3\n"
        "EMPTYCAP;\n"
        "LETTERS;abc\n"
        "DOTS;1.2.3\n"
        "INF;inf\n"
        "NAN;nan\n"
        ";10\n"
        "BIG;5000\n",
    )

    valid, invalid = read_capacities_from_csv(path)

    assert {(c.sector_name, c.hourly_capacity) for c in valid} == {("OK1", 12), ("BIG", 999)}
    assert len(invalid) == 8