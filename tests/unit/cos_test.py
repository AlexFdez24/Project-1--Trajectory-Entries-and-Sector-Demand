import pytest
from pathlib import Path

from datetime import date, time

from src.parsers.cos_parser import parse_cos


COS_CONTENT = """#;OPENING_SCHEME;1;383;20140206;20140305;16556;EAR_P
06/02/2014;BIRDCTA;00:00;23:59;CONF1;E
06/02/2014;BIRDICTA;00:00;23:59;CNF1;E
06/02/2014;EBBUCTA;05:40;06:19;CE2W2H;E
"""

# ==============================================================================================
# Function: test_parse_cos_header
# Description: Verifies parse cos header.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_cos_header(tmp_path):
    file_path = tmp_path / "test.cos"
    file_path.write_text(COS_CONTENT)

    result = parse_cos(file_path)
    header = result.header

    assert header.marker == "#"
    assert header.file_type == "OPENING_SCHEME"
    assert header.version == 1
    assert header.airac_cycle == 383
    assert header.airac_start_date == date(2014, 2, 6)
    assert header.airac_end_date == date(2014, 3, 5)
    assert header.number_of_records == 16556
    assert header.datasource == "EAR_P"

# ==============================================================================================
# Function: test_parse_cos_records
# Description: Verifies parse cos records.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_cos_records(tmp_path):
    file_path = tmp_path / "test.cos"
    file_path.write_text(COS_CONTENT)

    result = parse_cos(file_path)

    assert len(result.records) == 3

    first = result.records[0]

    assert first.date == date(2014, 2, 6)
    assert first.acc_name == "BIRDCTA"
    assert first.start_time == time(0, 0)
    assert first.end_time == time(23, 59)
    assert first.configuration_name == "CONF1"
    assert first.origin == "E"

    last = result.records[-1]

    assert last.acc_name == "EBBUCTA"
    assert last.start_time == time(5, 40)
    assert last.end_time == time(6, 19)
    assert last.configuration_name == "CE2W2H"

# ==============================================================================================
# Function: test_cos_invalid_date
# Description: Verifies cos invalid date.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_cos_invalid_date(tmp_path):
    content = """#;OPENING_SCHEME;1;383;20140206;20140305;1;EAR_P
INVALID_DATE;BIRDCTA;00:00;23:59;CONF1;E
"""

    file_path = tmp_path / "invalid.cos"
    file_path.write_text(content)

    with pytest.raises(ValueError):
        parse_cos(file_path)

# ==============================================================================================
# Function: test_parse_cos_on_real_project_file
# Description: Verifies parse cos on real project file.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_cos_on_real_project_file():
    real_file = Path("data/OpeningScheme_1608.cos")

    if not real_file.exists():
        pytest.skip("OpeningScheme_1608.cos no está en data/")

    result = parse_cos(real_file)

    assert result.header is None

    assert len(result.records) > 0

    for record in result.records:
        assert record.date is not None
        assert record.acc_name
        assert record.start_time is not None
        assert record.end_time is not None
        assert record.configuration_name
        assert record.origin in ("E", "T")