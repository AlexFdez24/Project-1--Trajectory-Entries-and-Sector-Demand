"""Native Qt offscreen rendering/inspector acceptance contracts.

Runs in a QApplication but does not need OpenGL, internet, files on disk or a
visible desktop.  Checking painter output is not a replacement for the manual
macOS/Windows UI acceptance checklist.
"""
from __future__ import annotations

import os
import sys
from dataclasses import replace
from importlib.util import find_spec
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest
from shapely.geometry import Polygon

if sys.platform.startswith("linux") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytestmark = [pytest.mark.gui, pytest.mark.skipif(find_spec("PySide6") is None,
                reason="Requires PySide6 and a QApplication")]


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    yield app
    app.processEvents()


def _render(widget, width, height):
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QImage, QPainter, QColor
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    try:
        widget.render(painter, QPoint(0, 0))
    finally:
        painter.end()
    assert not image.isNull()
    return image


def test_entry_day_chart_renders_empty_and_multi_peak_curve(qapp):
    from src.gui.main_window import EntriesDayChart

    chart = EntriesDayChart()
    chart.resize(740, 108)
    try:
        chart.set_values([])
        assert chart.peak_minute is None and chart.peak_count == 0
        empty = _render(chart, 740, 108)
        chart.set_values([(0, 0), (300, 4), (600, 2), (900, 9), (1439, 1)])
        assert chart.peak_minute == 900 and chart.peak_count == 9
        populated = _render(chart, 740, 108)
        # A curve must add coloured pixels inside the plot area, not just change metadata.
        differing = 0
        for x in range(50, 680, 8):
            for y in range(12, 80, 7):
                if empty.pixel(x, y) != populated.pixel(x, y):
                    differing += 1
        assert differing > 10
    finally:
        chart.close()


def test_entry_day_chart_handles_tiny_viewport_without_paint_errors(qapp):
    from src.gui.main_window import EntriesDayChart
    chart = EntriesDayChart()
    chart.resize(30, 108)
    try:
        chart.set_values([(600, 2)])
        image = _render(chart, 30, 108)
        assert image.width() == 30 and chart.peak_count == 2
    finally:
        chart.close()


@pytest.mark.parametrize("status", ["normal", "warning", "overloaded"])
def test_sector_footprint_draws_real_polygon_and_status_legend(qapp, status):
    from PySide6.QtCore import QPointF
    from src.gui.main_window import SectorFootprintPreview

    polygon = Polygon(
        [(0, 0), (100, 0), (100, 80), (0, 80)],
        holes=[[(30, 20), (70, 20), (70, 60), (30, 60)]],
    )
    map_view = NS(
        polygon_geometries=lambda geom: [geom],
        world_point=lambda lon, lat: QPointF(lon, lat),
    )
    preview = SectorFootprintPreview()
    try:
        preview.set_sector_geometry("CORE", polygon, map_view, 350, status)
        assert preview._sector_name == "CORE" and preview._status == status
        assert not preview._shape.isEmpty()
        assert preview._shape.boundingRect().width() == pytest.approx(100)
        # Exterior + interior rings should be retained, not replaced by bounding box.
        assert preview._shape.elementCount() >= 10
        painted = _render(preview, 310, 150)
        assert painted.pixel(2, 2) != painted.pixel(155, 75)
    finally:
        preview.close()


def test_sector_footprint_without_polygon_shows_graceful_empty_state(qapp):
    from src.gui.main_window import SectorFootprintPreview
    preview = SectorFootprintPreview()
    try:
        preview.set_sector_geometry(None, None, NS(polygon_geometries=Mock()), 350, None)
        assert preview._shape.isEmpty()
        assert preview._sector_name == ""
        _render(preview, 310, 150)
    finally:
        preview.close()


@pytest.mark.parametrize("call_sign, expected_title", [
    ("TST001", "TST001"), ("?", "TST001"), ("", "TST001"),
])
def test_flight_inspector_builds_real_user_summary_and_routes_to_map(
    qapp, synthetic_pipeline, call_sign, expected_title,
):
    from PySide6.QtWidgets import QWidget, QLabel
    from src.gui.gui_analysis import FlightInspectorDialog
    from src.models.sectors import OperationalSector

    entry = replace(synthetic_pipeline["entries"][0], call_sign=call_sign)
    trajectory = next(t for t in synthetic_pipeline["trajectories"]
                      if t.flight_identifier == entry.flight_identifier)
    elementary = synthetic_pipeline["airspace"].elementary_sectors["CORE"]
    sector = OperationalSector(
        name="CORE", volumes=elementary.volumes, is_collapsed=False,
        elementary_sector_names=["CORE"],
    )

    class MapStub(QWidget):
        def __init__(self):
            super().__init__()
            self.set_sectors = Mock()
            self.highlight_sector = Mock()
            self.display_flight_path = Mock()
            self.fit_to_sectors = Mock()

    assessment = NS(kind="boundary_exit", label="Boundary exit", description="Exit confirmed")
    dialog = FlightInspectorDialog(entry, trajectory, sector, MapStub, assessment)
    try:
        assert expected_title in dialog.windowTitle()
        assert dialog.map.inspector_mode is True
        values = [label.text() for label in dialog.findChildren(QLabel)]
        assert "10:10:00" in values
        assert "10:20:00" in values
        assert "10m 00s" in values
        assert any("Boundary exit" in text for text in values)
        dialog.map.highlight_sector.assert_called_once_with("CORE")
        dialog.map.display_flight_path.assert_called_once_with(trajectory, entry, assessment)
        assert dialog.map.set_sectors.call_count == 1
        sectors, level = dialog.map.set_sectors.call_args.args
        assert sectors[0].name == "CORE" and level == 300
    finally:
        dialog.close()
        qapp.processEvents()
