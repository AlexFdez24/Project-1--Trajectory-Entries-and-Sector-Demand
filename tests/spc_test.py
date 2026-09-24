import pytest

from datetime import date

from src.parsers.spc_parser import parse_spc


SPC_CONTENT = """#;AIRSPACE;2;383;20140206;20140305;4082;EAR_P
A;BENELUX;EB/EH;AREA;2;_
S;EB;NAS
S;EH;NAS
A;BICC;ICELAND AUAG;AUAG;6;_
S;BIRDCTA;AUA
S;BIRDICTA;AUA
S;BIRDTMA;AUA
S;BIRDTOCA;AUA
S;EKVGCTR;AUA
S;ENJACTR;AUA
"""


def test_parse_spc_header(tmp_path):
    file_path = tmp_path / "test.spc"
    file_path.write_text(SPC_CONTENT)

    result = parse_spc(file_path)
    header = result.header

    assert header.marker == "#"
    assert header.file_type == "AIRSPACE"
    assert header.version == 2
    assert header.airac_cycle == 383
    assert header.airac_start_date == date(2014, 2, 6)
    assert header.airac_end_date == date(2014, 3, 5)
    assert header.number_of_records == 4082
    assert header.datasource == "EAR_P"


def test_parse_spc_airspaces(tmp_path):
    file_path = tmp_path / "test.spc"
    file_path.write_text(SPC_CONTENT)

    result = parse_spc(file_path)

    assert len(result.airspaces) == 2

    benelux = result.airspaces[0]

    assert benelux.marker == "A"
    assert benelux.airspace_id == "BENELUX"
    assert benelux.name == "EB/EH"
    assert benelux.airspace_type == "AREA"
    assert benelux.number_of_sub_airspaces == 2
    assert benelux.category == "_"

    assert len(benelux.sub_airspaces) == 2
    assert benelux.sub_airspaces[0].marker == "S"
    assert benelux.sub_airspaces[0].name == "EB"
    assert benelux.sub_airspaces[0].airspace_type == "NAS"
    assert benelux.sub_airspaces[1].name == "EH"
    assert benelux.sub_airspaces[1].airspace_type == "NAS"


def test_spc_name_with_spaces(tmp_path):
    file_path = tmp_path / "test.spc"
    file_path.write_text(SPC_CONTENT)

    result = parse_spc(file_path)
    bicc = result.airspaces[1]

    assert bicc.airspace_id == "BICC"
    assert bicc.name == "ICELAND AUAG"
    assert bicc.airspace_type == "AUAG"
    assert bicc.number_of_sub_airspaces == 6
    assert len(bicc.sub_airspaces) == 6
    assert bicc.sub_airspaces[0].name == "BIRDCTA"
    assert bicc.sub_airspaces[-1].name == "ENJACTR"


def test_spc_invalid_sub_airspace(tmp_path):
    content = """#;AIRSPACE;2;383;20140206;20140305;1;EAR_P
A;TEST;Test;AREA;1;_
X;ABC;NAS
"""

    file_path = tmp_path / "invalid.spc"
    file_path.write_text(content)

    with pytest.raises(ValueError):
        parse_spc(file_path)
