"""Tests for src.services.entry_exporter."""

from datetime import datetime
from pathlib import Path

import pytest

from src.models.entry import Entry
from src.services.entry_exporter import export_entries_csv


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestExportEntriesCsv:
    """Tests for export_entries_csv."""

    def test_creates_file(self, tmp_path: Path):
        """Export creates the output file."""
        out = tmp_path / "entries.csv"
        result = export_entries_csv([_entry()], out)
        assert result == out
        assert out.exists()

    def test_header_row(self, tmp_path: Path):
        """First row contains the expected column headers."""
        out = tmp_path / "entries.csv"
        export_entries_csv([_entry()], out)
        lines = out.read_text().splitlines()
        assert lines[0] == "Trajectory;CallSign;Sector;Entry;Exit;Duration_s"

    def test_single_entry_values(self, tmp_path: Path):
        """A single entry produces the correct CSV row."""
        e = _entry(
            fid=42,
            call_sign="BAW123",
            sector="E_WEST",
            entry_h=8, entry_m=5, entry_s=0,
            exit_h=8, exit_m=12, exit_s=30,
            duration=450.0,
        )
        out = tmp_path / "entries.csv"
        export_entries_csv([e], out)
        lines = out.read_text().splitlines()
        assert len(lines) == 2  # header + 1 row
        assert lines[1] == "42;BAW123;E_WEST;08:05:00;08:12:30;450.0"

    def test_multiple_entries_sorted(self, tmp_path: Path):
        """Entries are sorted by (entry_time, flight_id, sector)."""
        e1 = _entry(fid=2, sector="B", entry_h=9, exit_h=9, exit_m=5, duration=300.0)
        e2 = _entry(fid=1, sector="A", entry_h=8, exit_h=8, exit_m=5, duration=300.0)
        out = tmp_path / "entries.csv"
        export_entries_csv([e1, e2], out)
        lines = out.read_text().splitlines()
        # e2 (08:00) should come before e1 (09:00)
        assert "1;TST001;A;08:00:00" in lines[1]
        assert "2;TST001;B;09:00:00" in lines[2]

    def test_sort_disabled(self, tmp_path: Path):
        """When sort=False, order is preserved as given."""
        e1 = _entry(fid=2, sector="B", entry_h=9, exit_h=9, exit_m=5, duration=300.0)
        e2 = _entry(fid=1, sector="A", entry_h=8, exit_h=8, exit_m=5, duration=300.0)
        out = tmp_path / "entries.csv"
        export_entries_csv([e1, e2], out, sort=False)
        lines = out.read_text().splitlines()
        # e1 first because sort=False
        assert "2;TST001;B;09:00:00" in lines[1]
        assert "1;TST001;A;08:00:00" in lines[2]

    def test_empty_entries(self, tmp_path: Path):
        """An empty list produces a file with only the header."""
        out = tmp_path / "entries.csv"
        export_entries_csv([], out)
        lines = out.read_text().splitlines()
        assert len(lines) == 1
        assert "Trajectory" in lines[0]

    def test_custom_delimiter(self, tmp_path: Path):
        """A custom delimiter is respected."""
        out = tmp_path / "entries.csv"
        export_entries_csv([_entry()], out, delimiter=",")
        lines = out.read_text().splitlines()
        assert lines[0] == "Trajectory,CallSign,Sector,Entry,Exit,Duration_s"

    def test_sub_second_duration(self, tmp_path: Path):
        """Duration with decimals is formatted correctly."""
        e = _entry(duration=123.4)
        out = tmp_path / "entries.csv"
        export_entries_csv([e], out)
        lines = out.read_text().splitlines()
        assert "123.4" in lines[1]

    def test_returns_path_object(self, tmp_path: Path):
        """Return value is a Path pointing to the written file."""
        out = tmp_path / "result.csv"
        result = export_entries_csv([], out)
        assert isinstance(result, Path)
        assert result == out
