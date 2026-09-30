"""Tests for trajectory entry detection.

Uses the same small Airspace fixture as airspace_model_test.py:

  Airblocks (coordinates in minutes of arc):
    A1: lon 0–10, lat 0–10   (FL 0–245)   ← ES_1
    A2: lon 5–15, lat 0–10   (FL 0–245)   ← ES_1
    A3: lon 0–10, lat 5–15   (FL 245–660) ← ES_2
    A4: lon 5–15, lat 5–15   (FL 245–660) ← ES_2

  Opening scheme (2014-02-06):
    06:00–12:00  → CONF_1 → ES_1
    12:00–20:00  → CONF_2 → CS_1 (= ES_1 + ES_2)
    20:00–00:00  → CONF_1 → ES_1

The detector now uses geometric line-polygon intersection to find ALL
intervals of time that a trajectory segment spends inside a sector
(both entry and exit), rather than only detecting outside→inside transitions.
"""

from datetime import date, datetime, time, timedelta
from types import SimpleNamespace

import pytest

from src.models.inputData import (
    Airblock,
    FileHeader,
    SectorListRecord,
    SpcFile,
    SpcAirspace,
    SubAirspace,
    ConfigurationFile,
    ConfigurationRecord,
    OpeningSchemeFile,
    OpeningSchemeRecord,
)
from src.models.inputData import AirspacePoint
from src.models.entry import Entry
from src.services.airspace_builder import build_airspace
from src.services.trajectory_entry_detector import detect_entries


# ---------------------------------------------------------------------------
# Helpers (duplicated from airspace_model_test.py for independence)
# ---------------------------------------------------------------------------

def _dummy_header(file_type: str = "SPC") -> FileHeader:
    return FileHeader(
        marker="H",
        file_type=file_type,
        version="1.0",
        airac_cycle="1402",
        airac_start_date="2014-02-06",
        airac_end_date="2014-03-05",
        number_of_records=0,
        datasource="TEST",
    )


def _rect(lon_min, lon_max, lat_min, lat_max) -> list[AirspacePoint]:
    return [
        AirspacePoint(longitude=lon_min, latitude=lat_min),
        AirspacePoint(longitude=lon_max, latitude=lat_min),
        AirspacePoint(longitude=lon_max, latitude=lat_max),
        AirspacePoint(longitude=lon_min, latitude=lat_max),
    ]


def _make_airblock(name: str, points: list[AirspacePoint]) -> Airblock:
    return Airblock(
        name=name,
        number_of_points=len(points),
        label_latitude=0.0,
        label_longitude=0.0,
        flights=0,
        bottom_level=0.0,
        top_level=660.0,
        surface=0,
        sector_num=0,
        flight_time=0.0,
        traffic_density=0.0,
        x_mileage=0,
        route_extension=0,
        value_1=0,
        value_2=0,
        points=points,
    )


def _seg(
    *,
    call_sign: str = "TST001",
    flight_identifier: int = 1,
    lon_begin: float,
    lat_begin: float,
    fl_begin: float,
    lon_end: float,
    lat_end: float,
    fl_end: float,
    seg_date: date | None = None,
    t_begin: time | None = None,
    t_end: time | None = None,
    seg_time: time | None = None,
):
    """Create a minimal fake TrajectorySegment using SimpleNamespace.

    If only seg_time is given, both time_begin and time_end default to it
    (zero-duration segment — useful for geometry-only checks).
    Use t_begin + t_end for segments that span real time.
    """
    d = seg_date or date(2014, 2, 6)
    if t_begin is not None and t_end is not None:
        tb, te = t_begin, t_end
    else:
        t = seg_time or time(9, 0)
        tb, te = t, t
    return SimpleNamespace(
        call_sign=call_sign,
        flight_identifier=flight_identifier,
        lon_begin=lon_begin,
        lat_begin=lat_begin,
        fl_begin=fl_begin,
        lon_end=lon_end,
        lat_end=lat_end,
        fl_end=fl_end,
        date_begin=d,
        time_begin=tb,
        date_end=d,
        time_end=te,
    )


def _traj(segments, flight_identifier: int = 1):
    """Create a minimal fake Trajectory using SimpleNamespace."""
    return SimpleNamespace(
        flight_identifier=flight_identifier,
        segments=segments,
    )


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def airspace():
    ab_A1 = _make_airblock("A1", _rect(0, 10, 0, 10))
    ab_A2 = _make_airblock("A2", _rect(5, 15, 0, 10))
    ab_A3 = _make_airblock("A3", _rect(0, 10, 5, 15))
    ab_A4 = _make_airblock("A4", _rect(5, 15, 5, 15))

    sls = [
        SectorListRecord(sector_name="ES_1", volume_sign="+", volume_name="A1", volume_bottom_level=0.0,   volume_top_level=245.0),
        SectorListRecord(sector_name="ES_1", volume_sign="+", volume_name="A2", volume_bottom_level=0.0,   volume_top_level=245.0),
        SectorListRecord(sector_name="ES_2", volume_sign="+", volume_name="A3", volume_bottom_level=245.0, volume_top_level=660.0),
        SectorListRecord(sector_name="ES_2", volume_sign="+", volume_name="A4", volume_bottom_level=245.0, volume_top_level=660.0),
    ]

    spc_file = SpcFile(
        header=_dummy_header("SPC"),
        airac_cycle="1402",
        airspaces=[
            SpcAirspace(
                marker="A",
                airspace_id="CS_1",
                name="CS_1",
                airspace_type="CS",
                number_of_sub_airspaces=2,
                category="",
                sub_airspaces=[
                    SubAirspace(marker="S", name="ES_1", airspace_type="ES"),
                    SubAirspace(marker="S", name="ES_2", airspace_type="ES"),
                ],
            )
        ],
    )

    cfg_file = ConfigurationFile(
        header=_dummy_header("CFG"),
        records=[
            ConfigurationRecord(acc_name="TESTACC", configuration_name="CONF_1", sector_name="ES_1"),
            ConfigurationRecord(acc_name="TESTACC", configuration_name="CONF_2", sector_name="CS_1"),
        ],
    )

    day = date(2014, 2, 6)
    cos_file = OpeningSchemeFile(
        header=_dummy_header("COS"),
        records=[
            OpeningSchemeRecord(
                date=day, acc_name="TESTACC", configuration_name="CONF_1",
                start_time=time(6,  0), end_time=time(11, 59), origin="P",
            ),
            OpeningSchemeRecord(
                date=day, acc_name="TESTACC", configuration_name="CONF_2",
                start_time=time(12, 0), end_time=time(19, 59), origin="P",
            ),
            OpeningSchemeRecord(
                date=day, acc_name="TESTACC", configuration_name="CONF_1",
                start_time=time(20, 0), end_time=time(23, 59), origin="P",
            ),
        ],
    )

    return build_airspace(
        airblocks=[ab_A1, ab_A2, ab_A3, ab_A4],
        sector_list=sls,
        spc_file=spc_file,
        configuration_file=cfg_file,
        opening_scheme_file=cos_file,
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestDetectEntries:

    def test_no_trajectories_returns_empty(self, airspace):
        result = detect_entries([], airspace)
        assert result == []

    def test_segment_entirely_outside_no_entry(self, airspace):
        # Far outside the airblocks (lon=50, lat=50)
        seg = _seg(
            lon_begin=50.0, lat_begin=50.0, fl_begin=100.0,
            lon_end=55.0,   lat_end=55.0,   fl_end=100.0,
        )
        result = detect_entries([_traj([seg])], airspace)
        assert result == []

    def test_segment_entirely_inside_detected(self, airspace):
        # Both begin and end are inside ES_1 (A1 block: lon 0–10, lat 0–10, FL 0–245).
        # The new detector computes time-inside intervals, so a segment
        # that is fully inside the sector polygon IS detected.
        seg = _seg(
            lon_begin=3.0, lat_begin=3.0, fl_begin=100.0,
            lon_end=4.0,   lat_end=4.0,   fl_end=100.0,
        )
        result = detect_entries([_traj([seg])], airspace)
        assert len(result) >= 1
        assert result[0].sector_name == "ES_1"

    def test_crossing_into_sector_detected(self, airspace):
        # Begin outside (lon=-5, lat=5), end inside A1 (lon=5, lat=5), FL 100 in ES_1 band
        seg = _seg(
            lon_begin=-5.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=5.0,    lat_end=5.0,   fl_end=100.0,
        )
        result = detect_entries([_traj([seg])], airspace)
        assert len(result) >= 1
        assert result[0].sector_name == "ES_1"
        assert result[0].call_sign == "TST001"

    def test_crossing_out_of_sector_detected(self, airspace):
        # Begin inside (lon=5, lat=5), end outside (lon=-5, lat=5), FL 100
        # The new detector detects the time spent inside (partial segment).
        seg = _seg(
            lon_begin=5.0,  lat_begin=5.0, fl_begin=100.0,
            lon_end=-5.0,   lat_end=5.0,   fl_end=100.0,
        )
        result = detect_entries([_traj([seg])], airspace)
        assert len(result) >= 1
        assert result[0].sector_name == "ES_1"

    def test_entry_correct_flight_identifier(self, airspace):
        seg = _seg(
            flight_identifier=42,
            lon_begin=-5.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=5.0,    lat_end=5.0,   fl_end=100.0,
        )
        result = detect_entries([_traj([seg], flight_identifier=42)], airspace)
        assert len(result) >= 1
        assert result[0].flight_identifier == 42

    def test_entry_correct_time(self, airspace):
        # Segment with actual time span: 09:20 to 09:40 crossing into the sector.
        # Entry time should be between start and end.
        seg = _seg(
            lon_begin=-5.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=5.0,    lat_end=5.0,   fl_end=100.0,
            seg_date=date(2014, 2, 6),
            t_begin=time(9, 20),
            t_end=time(9, 40),
        )
        result = detect_entries([_traj([seg])], airspace)
        assert len(result) >= 1
        entry = result[0]
        seg_start = datetime(2014, 2, 6, 9, 20)
        seg_end = datetime(2014, 2, 6, 9, 40)
        # entry_time must be within the segment time range
        assert seg_start <= entry.entry_time <= seg_end
        # exit_time must be >= entry_time and within segment
        assert entry.entry_time <= entry.exit_time <= seg_end

    def test_vertical_exclusion_no_entry_wrong_fl(self, airspace):
        # ES_1 covers FL 0–245 (exclusive at 245).
        # At 09:00 only CONF_1 → ES_1 is active.
        # FL 300 is NOT in ES_1 → no detection.
        seg = _seg(
            lon_begin=-5.0, lat_begin=5.0, fl_begin=300.0,
            lon_end=5.0,    lat_end=5.0,   fl_end=300.0,
        )
        result = detect_entries([_traj([seg])], airspace)
        assert result == []

    def test_entry_into_es2_at_correct_fl(self, airspace):
        # ES_2 covers A3 (lon 0–10, lat 5–15) at FL 245–660.
        # At 15:00 CONF_2 is active → CS_1 (= ES_1 + ES_2) is in use.
        seg = _seg(
            lon_begin=-5.0, lat_begin=8.0, fl_begin=300.0,
            lon_end=5.0,    lat_end=8.0,   fl_end=300.0,
            seg_time=time(15, 0),
        )
        result = detect_entries([_traj([seg])], airspace)
        # CS_1 should be active; it contains the ES_2 volume
        assert any(e.sector_name == "CS_1" for e in result)

    def test_sector_name_filter(self, airspace):
        # Filter to ES_1 only; should suppress any result for other sectors.
        seg = _seg(
            lon_begin=-5.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=5.0,    lat_end=5.0,   fl_end=100.0,
        )
        result = detect_entries([_traj([seg])], airspace, sector_names=["ES_1"])
        assert all(e.sector_name == "ES_1" for e in result)

    def test_multiple_segments_multiple_entries(self, airspace):
        seg1 = _seg(
            lon_begin=-5.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=5.0,    lat_end=5.0,   fl_end=100.0,
        )
        seg2 = _seg(
            call_sign="TST002",
            flight_identifier=2,
            lon_begin=-5.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=5.0,    lat_end=5.0,   fl_end=100.0,
        )
        t1 = _traj([seg1], flight_identifier=1)
        t2 = _traj([seg2], flight_identifier=2)
        result = detect_entries([t1, t2], airspace)
        assert len(result) == 2

    def test_no_active_sector_at_time(self, airspace):
        # Before 06:00 no configuration is active → no entries
        seg = _seg(
            lon_begin=-5.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=5.0,    lat_end=5.0,   fl_end=100.0,
            seg_time=time(3, 0),   # 03:00 — no opening period
        )
        result = detect_entries([_traj([seg])], airspace)
        assert result == []

    def test_minimum_time_filter(self, airspace):
        # A segment with real time span crossing the sector partially.
        # With a high minimum_time_seconds, short visits should be filtered out.
        seg = _seg(
            lon_begin=-5.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=5.0,    lat_end=5.0,   fl_end=100.0,
            t_begin=time(9, 0),
            t_end=time(9, 0, 5),   # only 5 seconds
        )
        # With minimum_time_seconds=10, the short visit should be excluded
        result = detect_entries(
            [_traj([seg])], airspace,
            minimum_time_seconds=10,
        )
        assert result == []

    def test_entry_has_duration(self, airspace):
        # Segment with real time span to verify duration is computed.
        seg = _seg(
            lon_begin=3.0, lat_begin=3.0, fl_begin=100.0,
            lon_end=4.0,   lat_end=4.0,   fl_end=100.0,
            t_begin=time(9, 0),
            t_end=time(9, 10),   # 10 minutes
        )
        result = detect_entries([_traj([seg])], airspace)
        assert len(result) >= 1
        # Segment is fully inside, so duration ≈ full segment duration (600 seconds)
        assert result[0].duration_seconds == pytest.approx(600.0, abs=1.0)

    def test_entry_returns_entry_objects(self, airspace):
        """Verify the detector returns Entry dataclass instances."""
        seg = _seg(
            lon_begin=-5.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=5.0,    lat_end=5.0,   fl_end=100.0,
        )
        result = detect_entries([_traj([seg])], airspace)
        assert len(result) >= 1
        assert isinstance(result[0], Entry)
        # Verify all Entry fields are present
        entry = result[0]
        assert hasattr(entry, 'flight_identifier')
        assert hasattr(entry, 'call_sign')
        assert hasattr(entry, 'sector_name')
        assert hasattr(entry, 'entry_time')
        assert hasattr(entry, 'exit_time')
        assert hasattr(entry, 'duration_seconds')
