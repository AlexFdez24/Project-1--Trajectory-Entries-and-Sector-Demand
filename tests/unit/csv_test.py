import pytest
from pathlib import Path

from src.parsers.csv_parser import read_capacities_from_csv
from src.models.capacity import Capacity


def test_read_real_csv_file():
    real_file = Path("data/capacity_sector_level.csv")

    if not real_file.exists():
        pytest.skip("capacity_sector_level.csv no está en data/")

    valid_capacities, invalid_records = read_capacities_from_csv(
        str(real_file)
    )

    # The real file must contain valid capacities
    assert len(valid_capacities) > 0

    # Invalid records must always be returned as a list
    assert isinstance(invalid_records, list)

    # Check all valid records
    for capacity in valid_capacities:
        assert isinstance(capacity, Capacity)
        assert capacity.sector_name
        assert isinstance(capacity.sector_name, str)

        assert isinstance(capacity.hourly_capacity, int)
        assert capacity.hourly_capacity >= 0

def _write(tmp_path, text):
    path = tmp_path / "cap.csv"
    path.write_text(text, encoding="utf-8")
    return str(path)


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
