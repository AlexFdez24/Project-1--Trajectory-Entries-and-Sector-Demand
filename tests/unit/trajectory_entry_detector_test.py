from datetime import date, datetime, time
from types import SimpleNamespace

import pytest

from src.models.entry import Entry
from src.models.inputData import (
    Airblock,
    AirspacePoint,
    ConfigurationFile,
    ConfigurationRecord,
    FileHeader,
    OpeningSchemeFile,
    OpeningSchemeRecord,
    SectorListRecord,
    SpcAirspace,
    SpcFile,
    SubAirspace,
)
from src.services.airspace_builder import (
    build_airspace,
)
from src.services.trajectory_entry_detector import (
    detect_entries,
)

# ==============================================================================================
# Function: _dummy_header
# Description: Provides a test helper for dummy header.
#
# Inputs:
#   file_type           : File type used by the test [str].
#
# Outputs:
#   return              : Value produced by the helper [FileHeader].
# ==============================================================================================
def _dummy_header(
    file_type: str = "SPC",
) -> FileHeader:

    return FileHeader(
        marker="H",
        file_type=file_type,
        version=1,
        airac_cycle=1402,
        airac_start_date=date(
            2014, 2, 6
        ),
        airac_end_date=date(
            2014, 3, 5
        ),
        number_of_records=0,
        datasource="TEST",
    )

# ==============================================================================================
# Function: _rect
# Description: Provides a test helper for rect.
#
# Inputs:
#   lon_min             : Lon min used by the test [float].
#   lon_max             : Lon max used by the test [float].
#   lat_min             : Lat min used by the test [float].
#   lat_max             : Lat max used by the test [float].
#
# Outputs:
#   return              : Value produced by the helper [list[AirspacePoint]].
# ==============================================================================================
def _rect(
    lon_min,
    lon_max,
    lat_min,
    lat_max,
) -> list[AirspacePoint]:

    return [
        AirspacePoint(
            longitude=lon_min,
            latitude=lat_min,
        ),
        AirspacePoint(
            longitude=lon_max,
            latitude=lat_min,
        ),
        AirspacePoint(
            longitude=lon_max,
            latitude=lat_max,
        ),
        AirspacePoint(
            longitude=lon_min,
            latitude=lat_max,
        ),
    ]

# ==============================================================================================
# Function: _make_airblock
# Description: Provides a test helper for make airblock.
#
# Inputs:
#   name                : Name used by the test [str].
#   points              : Points used by the test [list[AirspacePoint]].
#
# Outputs:
#   return              : Value produced by the helper [Airblock].
# ==============================================================================================
def _make_airblock(
    name: str,
    points: list[AirspacePoint],
) -> Airblock:

    return Airblock(
        name=name,
        number_of_points=len(points),
        label_latitude=0.0,
        label_longitude=0.0,
        flights=0.0,
        bottom_level=0.0,
        top_level=660.0,
        surface=0.0,
        sector_num=0.0,
        flight_time=0.0,
        traffic_density=0.0,
        x_mileage=0.0,
        route_extension=0.0,
        value_1=0.0,
        value_2=0.0,
        points=points,
    )

# ==============================================================================================
# Function: _seg
# Description: Provides a test helper for seg.
#
# Inputs:
#   call_sign           : Call sign used by the test [str].
#   flight_identifier   : Flight identifier used by the test [int].
#   lon_begin           : Lon begin used by the test [float].
#   lat_begin           : Lat begin used by the test [float].
#   fl_begin            : Fl begin used by the test [float].
#   lon_end             : Lon end used by the test [float].
#   lat_end             : Lat end used by the test [float].
#   fl_end              : Fl end used by the test [float].
#   seg_date            : Seg date used by the test [date | None].
#   t_begin             : T begin used by the test [time | None].
#   t_end               : T end used by the test [time | None].
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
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
):

    day = (
        seg_date
        or date(2014, 2, 6)
    )

    return SimpleNamespace(
        call_sign=call_sign,
        flight_identifier=(
            flight_identifier
        ),
        lon_begin=lon_begin,
        lat_begin=lat_begin,
        fl_begin=fl_begin,
        lon_end=lon_end,
        lat_end=lat_end,
        fl_end=fl_end,
        date_begin=day,
        time_begin=t_begin,
        date_end=day,
        time_end=t_end,
    )

# ==============================================================================================
# Function: _traj
# Description: Provides a test helper for traj.
#
# Inputs:
#   segments            : Segments used by the test [list[TrajectorySegment]].
#   flight_identifier   : Flight identifier used by the test [int].
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
def _traj(
    segments,
    flight_identifier: int = 1,
):

    return SimpleNamespace(
        flight_identifier=(
            flight_identifier
        ),
        segments=segments,
    )

@pytest.fixture

# ==============================================================================================
# Function: airspace
# Description: Provides a test helper for airspace.
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
def airspace():

    ab_a1 = _make_airblock(
        "A1",
        _rect(
            0, 10,
            0, 10,
        ),
    )

    ab_a2 = _make_airblock(
        "A2",
        _rect(
            5, 15,
            0, 10,
        ),
    )

    ab_a3 = _make_airblock(
        "A3",
        _rect(
            0, 10,
            5, 15,
        ),
    )

    ab_a4 = _make_airblock(
        "A4",
        _rect(
            5, 15,
            5, 15,
        ),
    )

    sls = [
        SectorListRecord(
            sector_name="ES_1",
            volume_sign="+",
            volume_name="A1",
            volume_bottom_level=0.0,
            volume_top_level=245.0,
        ),
        SectorListRecord(
            sector_name="ES_1",
            volume_sign="+",
            volume_name="A2",
            volume_bottom_level=0.0,
            volume_top_level=245.0,
        ),
        SectorListRecord(
            sector_name="ES_2",
            volume_sign="+",
            volume_name="A3",
            volume_bottom_level=245.0,
            volume_top_level=660.0,
        ),
        SectorListRecord(
            sector_name="ES_2",
            volume_sign="+",
            volume_name="A4",
            volume_bottom_level=245.0,
            volume_top_level=660.0,
        ),
    ]

    spc_file = SpcFile(
        header=_dummy_header(
            "SPC"
        ),
        airac_cycle=1402,
        airspaces=[
            SpcAirspace(
                marker="A",
                airspace_id="CS_1",
                name="CS_1",
                airspace_type="CS",
                number_of_sub_airspaces=2,
                category="",
                sub_airspaces=[
                    SubAirspace(
                        marker="S",
                        name="ES_1",
                        airspace_type="ES",
                    ),
                    SubAirspace(
                        marker="S",
                        name="ES_2",
                        airspace_type="ES",
                    ),
                ],
            ),
        ],
    )

    cfg_file = ConfigurationFile(
        header=_dummy_header(
            "CFG"
        ),
        records=[
            ConfigurationRecord(
                acc_name="TESTACC",
                configuration_name=(
                    "CONF_1"
                ),
                sector_name="ES_1",
            ),
            ConfigurationRecord(
                acc_name="TESTACC",
                configuration_name=(
                    "CONF_2"
                ),
                sector_name="CS_1",
            ),
        ],
    )

    day = date(
        2014, 2, 6
    )

    cos_file = OpeningSchemeFile(
        header=_dummy_header(
            "COS"
        ),
        records=[
            OpeningSchemeRecord(
                date=day,
                acc_name="TESTACC",
                configuration_name=(
                    "CONF_1"
                ),
                start_time=time(
                    6, 0
                ),
                end_time=time(
                    11, 59
                ),
                origin="P",
            ),
            OpeningSchemeRecord(
                date=day,
                acc_name="TESTACC",
                configuration_name=(
                    "CONF_2"
                ),
                start_time=time(
                    12, 0
                ),
                end_time=time(
                    19, 59
                ),
                origin="P",
            ),
            OpeningSchemeRecord(
                date=day,
                acc_name="TESTACC",
                configuration_name=(
                    "CONF_1"
                ),
                start_time=time(
                    20, 0
                ),
                end_time=time(
                    23, 59
                ),
                origin="P",
            ),
        ],
    )

    return build_airspace(
        airblocks=[
            ab_a1,
            ab_a2,
            ab_a3,
            ab_a4,
        ],
        sector_list=sls,
        spc_file=spc_file,
        configuration_file=(
            cfg_file
        ),
        opening_scheme_file=(
            cos_file
        ),
    )

# ==============================================================================================
# Class: TestDetectEntries
# Description: Groups test cases for testdetectentries.
# ==============================================================================================
class TestDetectEntries:

    def test_no_trajectories_returns_empty(
        self,
        airspace,
    ):

        result = detect_entries(
            [],
            airspace,
        )

        assert result == []


    def test_segment_entirely_outside(
        self,
        airspace,
    ):

        seg = _seg(
            lon_begin=50.0,
            lat_begin=50.0,
            fl_begin=100.0,
            lon_end=55.0,
            lat_end=55.0,
            fl_end=100.0,
            t_begin=time(
                9, 0
            ),
            t_end=time(
                9, 10
            ),
        )

        result = detect_entries(
            [_traj([seg])],
            airspace,
        )

        assert result == []

    def test_departure_inside_sector_is_counted(
        self,
        airspace,
    ):

        seg = _seg(
            lon_begin=3.0,
            lat_begin=3.0,
            fl_begin=100.0,
            lon_end=4.0,
            lat_end=4.0,
            fl_end=100.0,
            t_begin=time(9, 0),
            t_end=time(9, 10),
        )

        result = detect_entries(
            [_traj([seg])],
            airspace,
        )

        assert len(result) == 1
        entry = result[0]
        assert entry.sector_name == "ES_1"
        assert entry.entry_time == datetime(2014, 2, 6, 9, 0)
        assert entry.exit_time == datetime(2014, 2, 6, 9, 10)
        assert entry.duration_seconds == pytest.approx(600.0)

    def test_departure_inside_sector_then_exit(
        self,
        airspace,
    ):

        seg = _seg(
            lon_begin=5.0,
            lat_begin=5.0,
            fl_begin=100.0,
            lon_end=-5.0,
            lat_end=5.0,
            fl_end=100.0,
            t_begin=time(9, 0),
            t_end=time(9, 10),
        )

        result = detect_entries(
            [_traj([seg])],
            airspace,
        )

        assert len(result) == 1
        entry = result[0]
        assert entry.sector_name == "ES_1"
        assert entry.entry_time == datetime(2014, 2, 6, 9, 0)
        assert entry.exit_time == datetime(2014, 2, 6, 9, 5)
        assert entry.duration_seconds == pytest.approx(300.0)

    def test_full_crossing_detects_entry_and_exit(
        self,
        airspace,
    ):

        seg = _seg(
            lon_begin=-5.0,
            lat_begin=5.0,
            fl_begin=100.0,
            lon_end=20.0,
            lat_end=5.0,
            fl_end=100.0,
            t_begin=time(
                9, 0
            ),
            t_end=time(
                9, 25
            ),
        )

        result = detect_entries(
            [_traj([seg])],
            airspace,
        )

        assert len(result) == 1

        entry = result[0]

        assert (
            entry.sector_name
            == "ES_1"
        )

        assert (
            entry.entry_time
            == datetime(
                2014, 2, 6,
                9, 5,
            )
        )

        assert (
            entry.exit_time
            == datetime(
                2014, 2, 6,
                9, 20,
            )
        )

        assert (
            entry.duration_seconds
            == pytest.approx(
                900.0
            )
        )

    def test_entry_across_multiple_segments(
        self,
        airspace,
    ):

        seg1 = _seg(
            lon_begin=-5.0,
            lat_begin=5.0,
            fl_begin=100.0,
            lon_end=5.0,
            lat_end=5.0,
            fl_end=100.0,
            t_begin=time(
                9, 0
            ),
            t_end=time(
                9, 10
            ),
        )

        seg2 = _seg(
            lon_begin=5.0,
            lat_begin=5.0,
            fl_begin=100.0,
            lon_end=-5.0,
            lat_end=5.0,
            fl_end=100.0,
            t_begin=time(
                9, 10
            ),
            t_end=time(
                9, 20
            ),
        )

        result = detect_entries(
            [_traj(
                [seg1, seg2]
            )],
            airspace,
        )

        assert len(result) == 1

        entry = result[0]

        assert (
            entry.entry_time
            == datetime(
                2014, 2, 6,
                9, 5,
            )
        )

        assert (
            entry.exit_time
            == datetime(
                2014, 2, 6,
                9, 15,
            )
        )

        assert (
            entry.duration_seconds
            == pytest.approx(
                600.0
            )
        )

    def test_arrival_inside_sector_is_closed_at_last_point(
        self,
        airspace,
    ):

        seg = _seg(
            lon_begin=-5.0,
            lat_begin=5.0,
            fl_begin=100.0,
            lon_end=5.0,
            lat_end=5.0,
            fl_end=100.0,
            t_begin=time(9, 0),
            t_end=time(9, 10),
        )

        result = detect_entries(
            [_traj([seg])],
            airspace,
        )

        assert len(result) == 1
        entry = result[0]
        assert entry.sector_name == "ES_1"
        assert entry.entry_time == datetime(2014, 2, 6, 9, 5)
        assert entry.exit_time == datetime(2014, 2, 6, 9, 10)
        assert entry.duration_seconds == pytest.approx(300.0)

    def test_wrong_flight_level_no_entry(
        self,
        airspace,
    ):

        seg = _seg(
            lon_begin=-5.0,
            lat_begin=5.0,
            fl_begin=300.0,
            lon_end=20.0,
            lat_end=5.0,
            fl_end=300.0,
            t_begin=time(
                9, 0
            ),
            t_end=time(
                9, 25
            ),
        )

        result = detect_entries(
            [_traj([seg])],
            airspace,
        )

        assert result == []

    def test_collapsed_sector_entry(
        self,
        airspace,
    ):

        seg = _seg(
            lon_begin=-5.0,
            lat_begin=8.0,
            fl_begin=300.0,
            lon_end=20.0,
            lat_end=8.0,
            fl_end=300.0,
            t_begin=time(
                15, 0
            ),
            t_end=time(
                15, 25
            ),
        )

        result = detect_entries(
            [_traj([seg])],
            airspace,
        )

        assert len(result) == 1

        assert (
            result[0].sector_name
            == "CS_1"
        )

    def test_no_active_sector_no_entry(
        self,
        airspace,
    ):

        seg = _seg(
            lon_begin=-5.0,
            lat_begin=5.0,
            fl_begin=100.0,
            lon_end=20.0,
            lat_end=5.0,
            fl_end=100.0,
            t_begin=time(
                3, 0
            ),
            t_end=time(
                3, 25
            ),
        )

        result = detect_entries(
            [_traj([seg])],
            airspace,
        )

        assert result == []

    def test_minimum_time_filter(
        self,
        airspace,
    ):

        seg = _seg(
            lon_begin=-5.0,
            lat_begin=5.0,
            fl_begin=100.0,
            lon_end=20.0,
            lat_end=5.0,
            fl_end=100.0,
            t_begin=time(
                9, 0
            ),
            t_end=time(
                9, 0, 10
            ),
        )

        result = detect_entries(
            [_traj([seg])],
            airspace,
            minimum_time_seconds=7,
        )

        assert result == []

    def test_aircraft_inside_when_sector_activates_is_ignored(
        self,
        airspace,
    ):

        seg1 = _seg(
            lon_begin=3.0,
            lat_begin=8.0,
            fl_begin=300.0,
            lon_end=4.0,
            lat_end=8.0,
            fl_end=300.0,
            t_begin=time(
                11, 59, 50
            ),
            t_end=time(
                12, 0, 10
            ),
        )

        seg2 = _seg(
            lon_begin=4.0,
            lat_begin=8.0,
            fl_begin=300.0,
            lon_end=-5.0,
            lat_end=8.0,
            fl_end=300.0,
            t_begin=time(
                12, 0, 10
            ),
            t_end=time(
                12, 0, 20
            ),
        )

        result = detect_entries(
            [_traj(
                [seg1, seg2]
            )],
            airspace,
        )

        cs_entries = [
            entry
            for entry in result
            if entry.sector_name
            == "CS_1"
        ]

        assert cs_entries == []

    def test_new_entry_after_activation_is_detected(
        self,
        airspace,
    ):

        seg1 = _seg(
            lon_begin=3.0,
            lat_begin=8.0,
            fl_begin=300.0,
            lon_end=4.0,
            lat_end=8.0,
            fl_end=300.0,
            t_begin=time(
                11, 59, 50
            ),
            t_end=time(
                12, 0, 10
            ),
        )

        seg2 = _seg(
            lon_begin=4.0,
            lat_begin=8.0,
            fl_begin=300.0,
            lon_end=-5.0,
            lat_end=8.0,
            fl_end=300.0,
            t_begin=time(
                12, 0, 10
            ),
            t_end=time(
                12, 0, 20
            ),
        )

        seg3 = _seg(
            lon_begin=-5.0,
            lat_begin=8.0,
            fl_begin=300.0,
            lon_end=5.0,
            lat_end=8.0,
            fl_end=300.0,
            t_begin=time(
                12, 0, 20
            ),
            t_end=time(
                12, 0, 40
            ),
        )

        seg4 = _seg(
            lon_begin=5.0,
            lat_begin=8.0,
            fl_begin=300.0,
            lon_end=-5.0,
            lat_end=8.0,
            fl_end=300.0,
            t_begin=time(
                12, 0, 40
            ),
            t_end=time(
                12, 1, 0
            ),
        )

        result = detect_entries(
            [_traj(
                [
                    seg1,
                    seg2,
                    seg3,
                    seg4,
                ]
            )],
            airspace,
        )

        cs_entries = [
            entry
            for entry in result
            if entry.sector_name
            == "CS_1"
        ]

        assert len(
            cs_entries
        ) == 1

        entry = cs_entries[0]

        assert (
            entry.entry_time
            == datetime(
                2014, 2, 6,
                12, 0, 30,
            )
        )

        assert (
            entry.exit_time
            == datetime(
                2014, 2, 6,
                12, 0, 50,
            )
        )

    def test_entry_is_closed_when_sector_deactivates(
        self,
        airspace,
    ):

        seg1 = _seg(
            lon_begin=-5.0, lat_begin=8.0, fl_begin=300.0,
            lon_end=5.0, lat_end=8.0, fl_end=300.0,
            t_begin=time(19, 59, 40), t_end=time(19, 59, 50),
        )
        seg2 = _seg(
            lon_begin=5.0, lat_begin=8.0, fl_begin=300.0,
            lon_end=-5.0, lat_end=8.0, fl_end=300.0,
            t_begin=time(19, 59, 50), t_end=time(20, 0, 30),
        )

        result = detect_entries([_traj([seg1, seg2])], airspace)

        cs_entries = [e for e in result if e.sector_name == "CS_1"]
        assert len(cs_entries) == 1
        entry = cs_entries[0]
        assert entry.entry_time == datetime(2014, 2, 6, 19, 59, 45)
        assert entry.exit_time == datetime(2014, 2, 6, 20, 0, 0)
        assert entry.duration_seconds == pytest.approx(15.0)

    def test_sector_split_closes_big_sector_and_ignores_piece(
        self,
        airspace,
    ):
        seg1 = _seg(
            lon_begin=-5.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=5.0, lat_end=5.0, fl_end=100.0,
            t_begin=time(19, 59, 40), t_end=time(19, 59, 50),
        )
        seg2 = _seg(
            lon_begin=5.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=25.0, lat_end=5.0, fl_end=100.0,
            t_begin=time(19, 59, 50), t_end=time(20, 0, 30),
        )

        result = detect_entries([_traj([seg1, seg2])], airspace)

        cs_entries = [e for e in result if e.sector_name == "CS_1"]
        assert len(cs_entries) == 1
        assert cs_entries[0].entry_time == datetime(2014, 2, 6, 19, 59, 45)
        assert cs_entries[0].exit_time == datetime(2014, 2, 6, 20, 0, 0)
        assert [e for e in result if e.sector_name == "ES_1"] == []

    def test_no_new_entry_when_sector_reopens_with_aircraft_inside(
        self,
        airspace,
    ):
        seg1 = _seg(
            lon_begin=-5.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=5.0, lat_end=5.0, fl_end=100.0,
            t_begin=time(11, 59, 40), t_end=time(11, 59, 50),
        )
        seg2 = _seg(
            lon_begin=5.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=6.0, lat_end=5.0, fl_end=100.0,
            t_begin=time(11, 59, 50), t_end=time(20, 0, 10),
        )
        seg3 = _seg(
            lon_begin=6.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=25.0, lat_end=5.0, fl_end=100.0,
            t_begin=time(20, 0, 10), t_end=time(20, 0, 29),
        )

        result = detect_entries([_traj([seg1, seg2, seg3])], airspace)

        es_entries = [e for e in result if e.sector_name == "ES_1"]
        assert len(es_entries) == 1
        assert es_entries[0].entry_time == datetime(2014, 2, 6, 11, 59, 45)
        assert es_entries[0].exit_time == datetime(2014, 2, 6, 12, 0, 0)

    def test_reentry_is_not_merged_across_a_deactivation(
        self,
        airspace,
    ):
        seg1 = _seg(
            lon_begin=-5.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=5.0, lat_end=5.0, fl_end=100.0,
            t_begin=time(11, 59, 40), t_end=time(11, 59, 50),
        )
        seg2 = _seg(
            lon_begin=5.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=-5.0, lat_end=5.0, fl_end=100.0,
            t_begin=time(11, 59, 50), t_end=time(12, 0, 0),
        )
        seg3 = _seg(
            lon_begin=-5.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=-6.0, lat_end=5.0, fl_end=100.0,
            t_begin=time(12, 0, 0), t_end=time(20, 0, 0),
        )
        seg4 = _seg(
            lon_begin=-6.0, lat_begin=5.0, fl_begin=100.0,
            lon_end=5.0, lat_end=5.0, fl_end=100.0,
            t_begin=time(20, 0, 0), t_end=time(20, 0, 11),
        )

        result = detect_entries(
            [_traj([seg1, seg2, seg3, seg4])],
            airspace,
            reentry_time_seconds=40000,
        )

        es_entries = sorted(
            (e for e in result if e.sector_name == "ES_1"),
            key=lambda e: e.entry_time,
        )
        assert len(es_entries) == 2
        assert es_entries[0].entry_time == datetime(2014, 2, 6, 11, 59, 45)
        assert es_entries[0].exit_time == datetime(2014, 2, 6, 11, 59, 55)
        assert es_entries[1].entry_time == datetime(2014, 2, 6, 20, 0, 6)

    def test_multiple_flights(
        self,
        airspace,
    ):

        seg1 = _seg(
            flight_identifier=1,
            call_sign="TST001",
            lon_begin=-5.0,
            lat_begin=5.0,
            fl_begin=100.0,
            lon_end=20.0,
            lat_end=5.0,
            fl_end=100.0,
            t_begin=time(
                9, 0
            ),
            t_end=time(
                9, 25
            ),
        )

        seg2 = _seg(
            flight_identifier=2,
            call_sign="TST002",
            lon_begin=-5.0,
            lat_begin=5.0,
            fl_begin=100.0,
            lon_end=20.0,
            lat_end=5.0,
            fl_end=100.0,
            t_begin=time(
                9, 30
            ),
            t_end=time(
                9, 55
            ),
        )

        result = detect_entries(
            [
                _traj(
                    [seg1],
                    flight_identifier=1,
                ),
                _traj(
                    [seg2],
                    flight_identifier=2,
                ),
            ],
            airspace,
        )

        assert len(result) == 2

        flight_ids = {
            entry.flight_identifier
            for entry in result
        }

        assert flight_ids == {
            1,
            2,
        }

    def test_entry_returns_entry_object(
        self,
        airspace,
    ):

        seg = _seg(
            lon_begin=-5.0,
            lat_begin=5.0,
            fl_begin=100.0,
            lon_end=20.0,
            lat_end=5.0,
            fl_end=100.0,
            t_begin=time(
                9, 0
            ),
            t_end=time(
                9, 25
            ),
        )

        result = detect_entries(
            [_traj([seg])],
            airspace,
        )

        assert len(result) == 1

        assert isinstance(
            result[0],
            Entry,
        )

    def test_entry_exactly_at_waypoint_on_boundary(
        self,
        airspace,
    ):
        seg1 = _seg(
            lon_begin=-5.0,
            lat_begin=5.0,
            fl_begin=100.0,
            lon_end=0.0,
            lat_end=5.0,
            fl_end=100.0,
            t_begin=time(9, 0),
            t_end=time(9, 5),
        )
        seg2 = _seg(
            lon_begin=0.0,
            lat_begin=5.0,
            fl_begin=100.0,
            lon_end=20.0,
            lat_end=5.0,
            fl_end=100.0,
            t_begin=time(9, 5),
            t_end=time(9, 25),
        )

        result = detect_entries(
            [_traj([seg1, seg2])],
            airspace,
        )

        assert len(result) == 1
        assert result[0].sector_name == "ES_1"
        assert result[0].entry_time == datetime(2014, 2, 6, 9, 5)
        assert result[0].exit_time == datetime(2014, 2, 6, 9, 20)

    def test_entry_when_descent_reaches_top_level_at_waypoint(
        self,
        airspace,
    ):
        seg1 = _seg(
            lon_begin=2.0,
            lat_begin=5.0,
            fl_begin=300.0,
            lon_end=4.0,
            lat_end=5.0,
            fl_end=245.0,
            t_begin=time(9, 0),
            t_end=time(9, 2),
        )
        seg2 = _seg(
            lon_begin=4.0,
            lat_begin=5.0,
            fl_begin=245.0,
            lon_end=20.0,
            lat_end=5.0,
            fl_end=200.0,
            t_begin=time(9, 2),
            t_end=time(9, 18),
        )

        result = detect_entries(
            [_traj([seg1, seg2])],
            airspace,
        )

        assert len(result) == 1
        assert result[0].sector_name == "ES_1"
        assert result[0].entry_time == datetime(2014, 2, 6, 9, 2)
        assert result[0].exit_time == datetime(2014, 2, 6, 9, 13)