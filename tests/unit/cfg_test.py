from datetime import date
from pathlib import Path

import pytest

from src.models.inputData import ConfigurationFile, ConfigurationRecord, FileHeader
from src.parsers.cfg_parser import parse_cfg

# ==============================================================================================
# Function: test_parse_cfg_without_header
# Description: Verifies parse cfg without header.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_cfg_without_header(tmp_path: Path) -> None:
    file_path = tmp_path / "no_header.cfg"
    file_path.write_text(
        "BIRDCTA;CONF1;BIRDES\n"
        "BIRDCTA;CONF1;BIRDNO\n"
        "DAAACTA;CONF1;DAAASC\n"
    )

    result = parse_cfg(file_path)

    assert isinstance(result, ConfigurationFile)
    assert result.header is None
    assert result.records == [
        ConfigurationRecord(
            acc_name="BIRDCTA",
            configuration_name="CONF1",
            sector_name="BIRDES",
        ),
        ConfigurationRecord(
            acc_name="BIRDCTA",
            configuration_name="CONF1",
            sector_name="BIRDNO",
        ),
        ConfigurationRecord(
            acc_name="DAAACTA",
            configuration_name="CONF1",
            sector_name="DAAASC",
        ),
    ]

# ==============================================================================================
# Function: test_parse_cfg_ignores_blank_lines
# Description: Verifies parse cfg ignores blank lines.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_cfg_ignores_blank_lines(tmp_path: Path) -> None:
    file_path = tmp_path / "blank_lines.cfg"
    file_path.write_text(
        "\n"
        "BIRDCTA;CONF1;BIRDES\n"
        "\n"
        "   \n"
        "BIRDCTA;CONF1;BIRDNO\n"
    )

    result = parse_cfg(file_path)

    assert len(result.records) == 2

# ==============================================================================================
# Function: test_parse_cfg_strips_whitespace_around_fields
# Description: Verifies parse cfg strips whitespace around fields.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_cfg_strips_whitespace_around_fields(tmp_path: Path) -> None:
    file_path = tmp_path / "spaces.cfg"
    file_path.write_text("  BIRDCTA ; CONF1 ; BIRDES  \n")

    result = parse_cfg(file_path)

    assert result.records[0] == ConfigurationRecord(
        acc_name="BIRDCTA",
        configuration_name="CONF1",
        sector_name="BIRDES",
    )

# ==============================================================================================
# Function: test_parse_cfg_with_header
# Description: Verifies parse cfg with header.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_cfg_with_header(tmp_path: Path) -> None:
    file_path = tmp_path / "with_header.cfg"
    file_path.write_text(
        "#;CONFIGURATION;1;383;20140206;20140305;24398;EAR_P\n"
        "BIRDCTA;CONF1;BIRDES\n"
    )

    result = parse_cfg(file_path)

    assert result.header == FileHeader(
        marker="#",
        file_type="CONFIGURATION",
        version=1,
        airac_cycle=383,
        airac_start_date=date(2014, 2, 6),
        airac_end_date=date(2014, 3, 5),
        number_of_records=24398,
        datasource="EAR_P",
    )
    assert result.records == [
        ConfigurationRecord(
            acc_name="BIRDCTA",
            configuration_name="CONF1",
            sector_name="BIRDES",
        ),
    ]

# ==============================================================================================
# Function: test_parse_cfg_with_header_and_several_records
# Description: Verifies parse cfg with header and several records.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_cfg_with_header_and_several_records(tmp_path: Path) -> None:
    file_path = tmp_path / "with_header_multi.cfg"
    file_path.write_text(
        "#;CONFIGURATION;1;383;20140206;20140305;24398;EAR_P\n"
        "BIRDCTA;CONF1;BIRDES\n"
        "BIRDCTA;CONF1;BIRDNO\n"
        "DAAACTA;CONF1;DAAASC\n"
    )

    result = parse_cfg(file_path)

    assert len(result.records) == 3
    assert result.header is not None
    assert result.header.airac_cycle == 383

# ==============================================================================================
# Function: test_parse_cfg_raises_file_not_found_error
# Description: Verifies parse cfg raises file not found error.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_cfg_raises_file_not_found_error(tmp_path: Path) -> None:
    missing_file = tmp_path / "missing.cfg"

    with pytest.raises(FileNotFoundError):
        parse_cfg(missing_file)

# ==============================================================================================
# Function: test_parse_cfg_raises_value_error_on_empty_file
# Description: Verifies parse cfg raises value error on empty file.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_cfg_raises_value_error_on_empty_file(tmp_path: Path) -> None:
    file_path = tmp_path / "empty.cfg"
    file_path.write_text("")

    with pytest.raises(ValueError):
        parse_cfg(file_path)

# ==============================================================================================
# Function: test_parse_cfg_raises_value_error_on_invalid_record
# Description: Verifies parse cfg raises value error on invalid record.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_cfg_raises_value_error_on_invalid_record(tmp_path: Path) -> None:
    file_path = tmp_path / "invalid_record.cfg"
    file_path.write_text("BIRDCTA;CONF1\n")

    with pytest.raises(ValueError):
        parse_cfg(file_path)

# ==============================================================================================
# Function: test_parse_cfg_raises_value_error_on_invalid_header
# Description: Verifies parse cfg raises value error on invalid header.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_cfg_raises_value_error_on_invalid_header(tmp_path: Path) -> None:
    file_path = tmp_path / "invalid_header.cfg"
    file_path.write_text(
        "#;CONFIGURATION;1\n"
        "BIRDCTA;CONF1;BIRDES\n"
    )

    with pytest.raises(ValueError):
        parse_cfg(file_path)

# ==============================================================================================
# Function: test_parse_cfg_raises_value_error_on_invalid_header_date
# Description: Verifies parse cfg raises value error on invalid header date.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_cfg_raises_value_error_on_invalid_header_date(tmp_path: Path) -> None:
    file_path = tmp_path / "invalid_date.cfg"
    file_path.write_text(
        "#;CONFIGURATION;1;383;NOTADATE;20140305;24398;EAR_P\n"
        "BIRDCTA;CONF1;BIRDES\n"
    )

    with pytest.raises(ValueError):
        parse_cfg(file_path)

# ==============================================================================================
# Function: test_parse_cfg_error_message_includes_line_number
# Description: Verifies parse cfg error message includes line number.
#
# Inputs:
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_cfg_error_message_includes_line_number(tmp_path: Path) -> None:
    file_path = tmp_path / "invalid_record.cfg"
    file_path.write_text(
        "BIRDCTA;CONF1;BIRDES\n"
        "BIRDCTA;CONF1\n"
    )

    with pytest.raises(ValueError, match="line 2"):
        parse_cfg(file_path)

# ==============================================================================================
# Function: test_parse_cfg_on_real_project_file
# Description: Verifies parse cfg on real project file.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_parse_cfg_on_real_project_file() -> None:
    real_file = Path("data/Configuration_1608.cfg")

    if not real_file.exists():
        pytest.skip("Configuration_1608.cfg no está en data/")

    result = parse_cfg(real_file)

    assert result.header is None
    assert len(result.records) > 0
    assert all(r.sector_name for r in result.records)