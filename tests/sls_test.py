import pytest
from pathlib import Path

from src.parsers.sls_parser import parse_sls


SLS_CONTENT = """CASTOR_UP + GU 245 265
TMA + SLP 000 095
TMA + SLX 000 125
ABRON + TOP 45 660
"""


def test_parse_sls(tmp_path):
    file_path = tmp_path / "test.sls"
    file_path.write_text(SLS_CONTENT)

    records = parse_sls(file_path)

    assert len(records) == 4

    first = records[0]
    assert first.sector_name == "CASTOR_UP"
    assert first.volume_sign == "+"
    assert first.volume_name == "GU"
    assert first.volume_bottom_level == 245
    assert first.volume_top_level == 265

    second = records[1]
    assert second.sector_name == "TMA"
    assert second.volume_name == "SLP"
    assert second.volume_bottom_level == 0
    assert second.volume_top_level == 95

    last = records[3]
    assert last.sector_name == "ABRON"
    assert last.volume_sign == "+"
    assert last.volume_name == "TOP"
    assert last.volume_bottom_level == 45
    assert last.volume_top_level == 660


def test_sls_ignores_empty_lines(tmp_path):
    file_path = tmp_path / "test.sls"
    file_path.write_text("\nCASTOR_UP + GU 245 265\n\n")

    records = parse_sls(file_path)

    assert len(records) == 1


def test_sls_invalid_record(tmp_path):
    file_path = tmp_path / "invalid.sls"
    file_path.write_text("CASTOR_UP + GU 245\n")

    with pytest.raises(ValueError):
        parse_sls(file_path)

def test_parse_sls_on_real_project_file():
    real_file = Path("data/sectors_1608.sls")

    if not real_file.exists():
        pytest.skip("sectors_1608.sls no está en data/")

    records = parse_sls(real_file)

    # The real file must contain records
    assert len(records) > 0

    # Check that every record has been parsed correctly
    for record in records:
        assert record.sector_name
        assert record.volume_sign
        assert record.volume_name

        assert record.volume_bottom_level is not None
        assert record.volume_top_level is not None

        assert isinstance(record.volume_bottom_level, float)
        assert isinstance(record.volume_top_level, float)