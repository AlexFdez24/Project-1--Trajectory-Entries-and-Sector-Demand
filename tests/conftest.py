"""Shared deterministic input fixtures for the V-model verification suite.

Coordinates in ARE and SO6 are *minutes of arc*, as required by the project.
The fixtures never read or modify a user's real input files.
"""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pytest


DAY = date(2016, 7, 28)


def at(hour: int, minute: int = 0, second: int = 0) -> datetime:
    return datetime(2016, 7, 28, hour, minute, second)


def _so6_line(
    flight_id: int, begin: str, end: str, level: int,
    *, start_lon: int = -10, end_lon: int = 20, lat: int = 5,
) -> str:
    """One 20-column trajectory segment crossing a 0..10-minute airblock."""
    fields = [
        f"SEG{flight_id}", "LEBL", "LEMD", "A320", begin, end,
        str(level), str(level), "0", f"TST{flight_id:03d}",
        "160728", "160728", str(lat), str(start_lon),
        str(lat), str(end_lon), str(flight_id), "1", "30.0", "0",
    ]
    assert len(fields) == 20
    return " ".join(fields)


@pytest.fixture
def synthetic_files(tmp_path: Path) -> dict[str, Path]:
    """Independent, version-controlled scenario with four expected entries.

    CORE (FL100..400) opens at 09:00 and closes at 11:00.
    HIGH (FL400..600) stays open through 13:00.
    Three traffic segments intersect CORE before 11:00, one intersects HIGH
    after 11:00, one is outside both flight-level ranges, and one arrives
    at CORE after it has closed. Different sections validate different views.
    """
    inputs = {
        "ARE": (
            "4 5 5 0 100 600 0 0 0 0 0 0 0 0 BLOCK\n"
            "0 0\n0 10\n10 10\n10 0\n"
        ),
        "SLS": "CORE + BLOCK 100 400\nHIGH + BLOCK 400 600\n",
        "SPC": "A;MERGED;Merged sector;CS;2;_\nS;CORE;ES\nS;HIGH;ES\n",
        "CFG": (
            "TESTACC;MAIN;CORE\nTESTACC;MAIN;HIGH\n"
            "TESTACC;LATER;HIGH\nOTHERACC;OUTSIDE;CORE\n"
        ),
        "COS": (
            "28/07/2016;TESTACC;09:00;10:59;MAIN;E\n"
            "28/07/2016;TESTACC;11:00;12:59;LATER;E\n"
            "28/07/2016;OTHERACC;09:00;11:59;OUTSIDE;E\n"
        ),
        "SO6": "\n".join([
            _so6_line(1, "100000", "103000", 300),  # CORE 10:10..10:20
            _so6_line(2, "102000", "105000", 300),  # CORE 10:30..10:40
            _so6_line(3, "103500", "110500", 300),  # CORE 10:45..10:55
            _so6_line(4, "111500", "114500", 450),  # HIGH 11:25..11:35
            _so6_line(5, "100000", "103000", 650),  # outside vertical limits
            _so6_line(6, "111500", "114500", 300),  # CORE closed at this time
        ]) + "\n",
        "CAPACITY": "Sector;Capacity\nCORE;2\nHIGH;4\nBAD;0\n",
        "ACCS": "# list of ACCs\nTESTACC\n\n",
    }
    suffixes = {
        "ARE": "are", "SLS": "sls", "SPC": "spc", "CFG": "cfg",
        "COS": "cos", "SO6": "so6", "CAPACITY": "csv", "ACCS": "txt",
    }
    paths: dict[str, Path] = {}
    for key, content in inputs.items():
        path = tmp_path / f"scenario.{suffixes[key]}"
        path.write_text(content, encoding="utf-8")
        paths[key] = path
    return paths


@pytest.fixture
def synthetic_pipeline(synthetic_files: dict[str, Path]):
    """Real parsers + builder + detector, with a small deterministic dataset."""
    from src.parsers.accs_parser import parse_accs
    from src.parsers.csv_parser import read_capacities_from_csv
    from src.parsers.so6_parser import parse_so6
    from src.services.airspace_builder import load_airspace
    from src.services.trajectory_entry_detector import detect_entries

    paths = synthetic_files
    airspace = load_airspace(
        paths["ARE"], paths["SLS"], paths["SPC"], paths["CFG"],
        paths["COS"], acc_filter=parse_accs(paths["ACCS"]),
    )
    trajectories = parse_so6(paths["SO6"])
    capacities, invalid = read_capacities_from_csv(str(paths["CAPACITY"]))
    capacity_by_sector = {c.sector_name: c.hourly_capacity for c in capacities}
    entries = detect_entries(
        trajectories, airspace, minimum_time_seconds=30,
        reentry_time_seconds=60,
    )
    return {
        "paths": paths,
        "airspace": airspace,
        "trajectories": trajectories,
        "capacities": capacity_by_sector,
        "invalid_capacities": invalid,
        "entries": entries,
    }


def pytest_addoption(parser):
    """Enable resource-heavy runs explicitly rather than in every local edit."""
    parser.addoption(
        "--run-full-dataset", action="store_true", default=False,
        help="Run the ~15-50 s, memory-intensive SO6 regression on supplied files",
    )
    parser.addoption(
        "--run-gui", action="store_true", default=False,
        help="Enable optional Qt desktop smoke tests (requires PySide6/display)",
    )


def pytest_collection_modifyitems(config, items):
    legacy_tests = Path(__file__).resolve().parent
    unit_tests = legacy_tests / "unit"
    for item in items:
        # Existing *_test.py modules may be at tests/ or tests/unit/;
        # both layouts must receive the unit marker after reorganisation.
        if Path(item.path).parent.resolve() in (legacy_tests, unit_tests):
            item.add_marker(pytest.mark.unit)
            if "real" in item.name:
                item.add_marker(pytest.mark.real_data)
        if "slow" in item.keywords and not config.getoption("--run-full-dataset"):
            item.add_marker(pytest.mark.skip(reason="Use --run-full-dataset for full SO6 regression"))
        if "gui" in item.keywords and not config.getoption("--run-gui"):
            item.add_marker(pytest.mark.skip(reason="Use --run-gui on a desktop with Qt"))
