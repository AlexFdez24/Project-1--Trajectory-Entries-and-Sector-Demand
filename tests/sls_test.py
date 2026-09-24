import pytest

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
