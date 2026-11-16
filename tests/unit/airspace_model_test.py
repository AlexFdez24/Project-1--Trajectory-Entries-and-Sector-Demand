from __future__ import annotations

from datetime import date, datetime, time

import pytest

from src.models.inputData import AirspacePoint
from src.models.sectors import (
    Airspace,
    CollapsedSector,
    Configuration,
    ElementarySector,
    OpeningPeriod,
    OperationalSector,
    Volume,
)
from src.services.airspace_builder import build_airspace, COLLAPSED_SECTOR_TYPES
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
def _rect(lon_min, lon_max, lat_min, lat_max) -> list[AirspacePoint]:
    return [
        AirspacePoint(longitude=lon_min, latitude=lat_min),
        AirspacePoint(longitude=lon_max, latitude=lat_min),
        AirspacePoint(longitude=lon_max, latitude=lat_max),
        AirspacePoint(longitude=lon_min, latitude=lat_max),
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

@pytest.fixture

# ==============================================================================================
# Function: airspace
# Description: Provides a test helper for airspace.
#
# Outputs:
#   return              : Value produced by the helper [Airspace].
# ==============================================================================================
def airspace() -> Airspace:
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
                start_time=time(6, 0), end_time=time(11, 59), origin="P",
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

# ==============================================================================================
# Class: TestVolume
# Description: Groups test cases for testvolume.
# ==============================================================================================
class TestVolume:

    def test_contains_level_inside(self):
        v = Volume("A1", 0.0, 245.0, _rect(0, 10, 0, 10))
        assert v.contains_level(100.0) is True

    def test_contains_level_at_bottom(self):
        v = Volume("A1", 0.0, 245.0, _rect(0, 10, 0, 10))
        assert v.contains_level(0.0) is True

    def test_contains_level_at_top_exclusive(self):
        v = Volume("A1", 0.0, 245.0, _rect(0, 10, 0, 10))
        assert v.contains_level(245.0) is False

    def test_contains_level_above(self):
        v = Volume("A1", 0.0, 245.0, _rect(0, 10, 0, 10))
        assert v.contains_level(300.0) is False

    def test_overlaps_levels_partial(self):
        v = Volume("A1", 100.0, 300.0, _rect(0, 10, 0, 10))
        assert v.overlaps_levels(50.0, 150.0) is True

    def test_overlaps_levels_above(self):
        v = Volume("A1", 100.0, 300.0, _rect(0, 10, 0, 10))
        assert v.overlaps_levels(300.0, 400.0) is False

    def test_overlaps_levels_reversed_args(self):
        v = Volume("A1", 100.0, 300.0, _rect(0, 10, 0, 10))
        assert v.overlaps_levels(200.0, 50.0) is True

    def test_polygon_is_cached(self):
        v = Volume("A1", 0.0, 245.0, _rect(0, 10, 0, 10))
        p1 = v.polygon
        p2 = v.polygon
        assert p1 is p2

# ==============================================================================================
# Class: TestElementarySector
# Description: Groups test cases for testelementarysector.
# ==============================================================================================
class TestElementarySector:

    def test_bottom_and_top_level(self, airspace):
        es1 = airspace.elementary_sectors["ES_1"]
        assert es1.bottom_level == 0.0
        assert es1.top_level == 245.0

    def test_volume_count(self, airspace):
        es1 = airspace.elementary_sectors["ES_1"]
        assert len(es1.volumes) == 2

# ==============================================================================================
# Class: TestElementarySectorsOf
# Description: Groups test cases for testelementarysectorsof.
# ==============================================================================================
class TestElementarySectorsOf:

    def test_resolve_elementary_sector(self, airspace):
        result = airspace.elementary_sectors_of("ES_1")
        assert len(result) == 1
        assert result[0].name == "ES_1"

    def test_resolve_collapsed_sector(self, airspace):
        result = airspace.elementary_sectors_of("CS_1")
        names = [es.name for es in result]
        assert "ES_1" in names
        assert "ES_2" in names

    def test_resolve_unknown_name(self, airspace):
        result = airspace.elementary_sectors_of("UNKNOWN")
        assert result == []

# ==============================================================================================
# Class: TestOperationalSector
# Description: Groups test cases for testoperationalsector.
# ==============================================================================================
class TestOperationalSector:

    def test_elementary_sector_not_collapsed(self, airspace):
        op = airspace.operational_sector("ES_1")
        assert op is not None
        assert op.is_collapsed is False

    def test_collapsed_sector_is_collapsed(self, airspace):
        op = airspace.operational_sector("CS_1")
        assert op is not None
        assert op.is_collapsed is True

    def test_collapsed_sector_volume_count(self, airspace):
        op = airspace.operational_sector("CS_1")
        assert len(op.volumes) == 4

    def test_unknown_sector_returns_none(self, airspace):
        assert airspace.operational_sector("GHOST") is None

    def test_footprint_is_polygon(self, airspace):
        from shapely.geometry.base import BaseGeometry
        op = airspace.operational_sector("ES_1")
        assert isinstance(op.footprint, BaseGeometry)

# ==============================================================================================
# Class: TestOpeningPeriod
# Description: Groups test cases for testopeningperiod.
# ==============================================================================================
class TestOpeningPeriod:

    def test_contains_moment_inside(self):
        period = OpeningPeriod(
            day=date(2014, 2, 6),
            acc_name="TESTACC",
            configuration_name="CONF_1",
            start_time=time(6, 0),
            end_time=time(11, 59),
        )
        assert period.contains(datetime(2014, 2, 6, 9, 0)) is True

    def test_contains_moment_at_start(self):
        period = OpeningPeriod(
            day=date(2014, 2, 6),
            acc_name="TESTACC",
            configuration_name="CONF_1",
            start_time=time(6, 0),
            end_time=time(11, 59),
        )
        assert period.contains(datetime(2014, 2, 6, 6, 0)) is True

    def test_does_not_contain_moment_before_start(self):
        period = OpeningPeriod(
            day=date(2014, 2, 6),
            acc_name="TESTACC",
            configuration_name="CONF_1",
            start_time=time(6, 0),
            end_time=time(11, 59),
        )
        assert period.contains(datetime(2014, 2, 6, 5, 59)) is False

    def test_end_is_exclusive_at_raw_end_plus_1min(self):
        period = OpeningPeriod(
            day=date(2014, 2, 6),
            acc_name="TESTACC",
            configuration_name="CONF_1",
            start_time=time(6, 0),
            end_time=time(11, 59),
        )
        assert period.contains(datetime(2014, 2, 6, 12, 0)) is False

# ==============================================================================================
# Class: TestActiveConfiguration
# Description: Groups test cases for testactiveconfiguration.
# ==============================================================================================
class TestActiveConfiguration:

    def test_conf1_active_at_0900(self, airspace):
        cfg = airspace.active_configuration("TESTACC", datetime(2014, 2, 6, 9, 0))
        assert cfg is not None
        assert cfg.name == "CONF_1"

    def test_conf2_active_at_1500(self, airspace):
        cfg = airspace.active_configuration("TESTACC", datetime(2014, 2, 6, 15, 0))
        assert cfg is not None
        assert cfg.name == "CONF_2"

    def test_no_config_for_unknown_acc(self, airspace):
        cfg = airspace.active_configuration("UNKNOWN", datetime(2014, 2, 6, 9, 0))
        assert cfg is None

    def test_active_sectors_at_0900_returns_es1(self, airspace):
        sectors = airspace.active_sector_names(datetime(2014, 2, 6, 9, 0))
        assert "ES_1" in sectors

    def test_active_sectors_at_1500_returns_cs1(self, airspace):
        sectors = airspace.active_sector_names(datetime(2014, 2, 6, 15, 0))
        assert "CS_1" in sectors