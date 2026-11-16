from datetime import datetime
from pathlib import Path

from src.models.entry import Entry
from src.services.entry_exporter import export_entries_csv

# ==============================================================================================
# Function: _entry
# Description: Provides a test helper for entry.
#
# Inputs:
#   fid                 : Fid used by the test [int].
#   call_sign           : Call sign used by the test [str].
#   sector              : Sector used by the test [str].
#   entry_h             : Entry h used by the test [int].
#   entry_m             : Entry m used by the test [int].
#   entry_s             : Entry s used by the test [int].
#   exit_h              : Exit h used by the test [int].
#   exit_m              : Exit m used by the test [int].
#   exit_s              : Exit s used by the test [int].
#   duration            : Duration used by the test [float].
#
# Outputs:
#   return              : Value produced by the helper [Entry].
# ==============================================================================================
def _entry(
    fid: int = 1,
    call_sign: str = "TST001",
    sector: str = "SECT_A",
    entry_h: int = 8,
    entry_m: int = 0,
    entry_s: int = 0,
    exit_h: int = 8,
    exit_m: int = 10,
    exit_s: int = 0,
    duration: float = 600.0,
) -> Entry:
    return Entry(
        flight_identifier=fid,
        call_sign=call_sign,
        sector_name=sector,
        entry_time=datetime(2016, 7, 28, entry_h, entry_m, entry_s),
        exit_time=datetime(2016, 7, 28, exit_h, exit_m, exit_s),
        duration_seconds=duration,
    )

# ==============================================================================================
# Class: TestExportEntriesCsv
# Description: Groups test cases for testexportentriescsv.
# ==============================================================================================
class TestExportEntriesCsv:

    def test_creates_file(self, tmp_path: Path):
        out = tmp_path / "entries.csv"

        result = export_entries_csv([_entry()], out)

        assert result == out
        assert out.exists()

    def test_header_row(self, tmp_path: Path):
        out = tmp_path / "entries.csv"

        export_entries_csv([_entry()], out)

        lines = out.read_text().splitlines()

        assert lines[0] == "Trajectory;Sector;Entry;Exit;Duration_s"

    def test_single_entry_values(self, tmp_path: Path):
        entry = _entry(
            fid=42,
            call_sign="BAW123",
            sector="E_WEST",
            entry_h=8,
            entry_m=5,
            entry_s=0,
            exit_h=8,
            exit_m=12,
            exit_s=30,
            duration=450.0,
        )

        out = tmp_path / "entries.csv"

        export_entries_csv([entry], out)

        lines = out.read_text().splitlines()

        assert len(lines) == 2
        assert lines[1] == "42;E_WEST;08:05:00;08:12:30;450"

    def test_callsign_not_exported(self, tmp_path: Path):
        entry = _entry(
            fid=42,
            call_sign="BAW123",
            sector="E_WEST",
        )

        out = tmp_path / "entries.csv"

        export_entries_csv([entry], out)

        content = out.read_text()

        assert "CallSign" not in content
        assert "BAW123" not in content

    def test_multiple_entries_sorted(self, tmp_path: Path):
        e1 = _entry(
            fid=2,
            sector="B",
            entry_h=9,
            exit_h=9,
            exit_m=5,
            duration=300.0,
        )

        e2 = _entry(
            fid=1,
            sector="A",
            entry_h=8,
            exit_h=8,
            exit_m=5,
            duration=300.0,
        )

        out = tmp_path / "entries.csv"

        export_entries_csv([e1, e2], out)

        lines = out.read_text().splitlines()

        assert "1;A;08:00:00" in lines[1]
        assert "2;B;09:00:00" in lines[2]

    def test_sort_disabled(self, tmp_path: Path):
        e1 = _entry(
            fid=2,
            sector="B",
            entry_h=9,
            exit_h=9,
            exit_m=5,
            duration=300.0,
        )

        e2 = _entry(
            fid=1,
            sector="A",
            entry_h=8,
            exit_h=8,
            exit_m=5,
            duration=300.0,
        )

        out = tmp_path / "entries.csv"

        export_entries_csv([e1, e2], out, sort=False)

        lines = out.read_text().splitlines()

        assert "2;B;09:00:00" in lines[1]
        assert "1;A;08:00:00" in lines[2]

    def test_empty_entries(self, tmp_path: Path):
        out = tmp_path / "entries.csv"

        export_entries_csv([], out)

        lines = out.read_text().splitlines()

        assert len(lines) == 1
        assert lines[0] == "Trajectory;Sector;Entry;Exit;Duration_s"

    def test_custom_delimiter(self, tmp_path: Path):
        out = tmp_path / "entries.csv"

        export_entries_csv([_entry()], out, delimiter=",")

        lines = out.read_text().splitlines()

        assert lines[0] == "Trajectory,Sector,Entry,Exit,Duration_s"

    def test_duration_without_decimals(self, tmp_path: Path):
        entry = _entry(duration=123.4)

        out = tmp_path / "entries.csv"

        export_entries_csv([entry], out)

        lines = out.read_text().splitlines()

        assert lines[1].endswith(";123")

    def test_duration_rounds_to_nearest_second(self, tmp_path: Path):
        entry = _entry(duration=123.6)

        out = tmp_path / "entries.csv"

        export_entries_csv([entry], out)

        lines = out.read_text().splitlines()

        assert lines[1].endswith(";124")

    def test_time_without_milliseconds(self, tmp_path: Path):
        entry = Entry(
            flight_identifier=1,
            call_sign="TST001",
            sector_name="SECT_A",
            entry_time=datetime(2016, 7, 28, 8, 5, 10, 583000),
            exit_time=datetime(2016, 7, 28, 8, 10, 20, 927000),
            duration_seconds=310.3,
        )

        out = tmp_path / "entries.csv"

        export_entries_csv([entry], out)

        lines = out.read_text().splitlines()

        assert lines[1] == "1;SECT_A;08:05:10;08:10:20;310"

    def test_returns_path_object(self, tmp_path: Path):
        out = tmp_path / "result.csv"

        result = export_entries_csv([], out)

        assert isinstance(result, Path)
        assert result == out