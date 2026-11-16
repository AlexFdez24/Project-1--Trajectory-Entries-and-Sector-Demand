from __future__ import annotations

import os
import sys
from importlib.util import find_spec

import numpy as np
import pytest

if sys.platform.startswith('linux') and not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

pytestmark = [pytest.mark.gui, pytest.mark.skipif(find_spec('PySide6') is None, reason='PySide6 unavailable')]

@pytest.fixture(scope='module')

# ==============================================================================================
# Function: qapp
# Description: Provides a test helper for qapp.
#
# Outputs:
#   return              : Value produced by the helper [Generator].
# ==============================================================================================
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    yield app
    app.processEvents()

# ==============================================================================================
# Function: sector
# Description: Provides a test helper for sector.
#
# Inputs:
#   name                : Name used by the test [str].
#   d0                  : D0 used by the test [float].
#   d1                  : D1 used by the test [float].
#   low                 : Low used by the test [int].
#   high                : High used by the test [int].
#   primary             : Primary used by the test [bool].
#   selected            : Selected used by the test [bool].
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
def sector(name='CORE', *, d0=10, d1=60, low=200, high=400, primary=True, selected=False):
    from src.gui.section_view import SectionSector
    return SectionSector(name, d0, d1, low, high, '#93c5fd', .6, '#2563eb', '#000000', primary, selected, 'FL200–400')

@pytest.mark.parametrize(('span', 'ticks', 'expected'), [
    (0, 5, 1.0), (17, 4, 5.0), (50, 5, 10.0), (160, 4, 50.0), (1000, 10, 100.0),
])

# ==============================================================================================
# Function: test_axis_tick_spacing_is_human_readable
# Description: Verifies axis tick spacing is human readable.
#
# Inputs:
#   span                : Span used by the test [int].
#   ticks               : Ticks used by the test [int].
#   expected            : Expected result used for comparison [float].
#   qapp                : Qapp used by the test [QApplication].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_axis_tick_spacing_is_human_readable(span, ticks, expected, qapp):
    from src.gui.section_view import _nice_step
    assert _nice_step(span, ticks) == expected

# ==============================================================================================
# Function: test_section_data_defaults_do_not_share_mutable_state
# Description: Verifies section data defaults do not share mutable state.
#
# Inputs:
#   qapp                : Qapp used by the test [QApplication].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_section_data_defaults_do_not_share_mutable_state(qapp):
    from src.gui.section_view import SectionData
    first, second = SectionData(), SectionData()
    first.sectors.append(sector())
    first.aircraft = np.array([[10., 300.]])
    assert not second.sectors
    assert second.aircraft.shape == (0, 2)

# ==============================================================================================
# Function: test_plot_coordinates_are_monotonic_and_respect_flight_levels
# Description: Verifies plot coordinates are monotonic and respect flight levels.
#
# Inputs:
#   qapp                : Qapp used by the test [QApplication].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_plot_coordinates_are_monotonic_and_respect_flight_levels(qapp):
    from src.gui.section_view import _ProfileCanvas, SectionData
    canvas = _ProfileCanvas()
    canvas.resize(700, 380)
    try:
        canvas.set_data(SectionData(length=100, flight_level=350, sectors=[sector()]))
        rect = canvas.plot_rect()
        x, y = canvas.to_screen(np.array([0., 50., 100.]), np.array([0., 200., 400.]))
        assert x[0] == pytest.approx(rect.left())
        assert x[-1] == pytest.approx(rect.right())
        assert x[0] < x[1] < x[2]
        assert y[0] > y[1] > y[2]
        assert canvas.level_range()[1] >= 450
    finally:
        canvas.close()

# ==============================================================================================
# Function: test_hit_test_prioritises_primary_and_selected_sectors
# Description: Verifies hit test prioritises primary and selected sectors.
#
# Inputs:
#   qapp                : Qapp used by the test [QApplication].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_hit_test_prioritises_primary_and_selected_sectors(qapp):
    from src.gui.section_view import _ProfileCanvas, SectionData
    from PySide6.QtCore import QPointF
    canvas = _ProfileCanvas()
    canvas.resize(700, 380)
    try:
        underlying = sector('CONTEXT', primary=False)
        selected = sector('ACTIVE', primary=True, selected=True)
        canvas.set_data(SectionData(length=100, sectors=[underlying, selected]))
        rect = canvas.sector_rect(selected)
        hits = canvas.sectors_at(QPointF(rect.center()))
        assert [s.name for s in hits] == ['ACTIVE', 'CONTEXT']
        assert canvas.sectors_at(QPointF(-10, -10)) == []
    finally:
        canvas.close()

# ==============================================================================================
# Function: test_section_panel_summary_and_controls
# Description: Verifies section panel summary and controls.
#
# Inputs:
#   qapp                : Qapp used by the test [QApplication].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_section_panel_summary_and_controls(qapp):
    from src.gui.section_view import SectionData, SectionProfileView
    panel = SectionProfileView()
    events = {'corridor': [], 'expanded': [], 'window': [], 'close': []}
    panel.corridor_changed.connect(events['corridor'].append)
    panel.expand_toggled.connect(events['expanded'].append)
    panel.window_toggled.connect(events['window'].append)
    panel.close_requested.connect(lambda: events['close'].append(True))
    try:
        assert panel.corridor() == 10
        panel.corridor_input.setValue(15)
        assert events['corridor'][-1] == 15
        panel.set_data(SectionData(length=80, sectors=[sector('CORE'), sector('CORE', d0=65, d1=70)],
                                   aircraft=np.array([[25., 300.]]), time_text='10:30'))
        assert '80 NM' in panel.summary.text()
        assert '1 sectors' in panel.summary.text()
        assert '1 aircraft' in panel.summary.text()
        assert '10:30' in panel.summary.text()
        panel.expand_button.setChecked(True)
        assert events['expanded'] == [True]
        panel.set_button_checked(panel.expand_button, False)
        assert events['expanded'] == [True]
        panel.window_button.setChecked(True)
        assert events['window'] == [True]
        from PySide6.QtWidgets import QPushButton
        close_button = next(b for b in panel.findChildren(QPushButton) if b.text() == '✕')
        close_button.click()
        assert events['close'] == [True]
    finally:
        panel.close()

# ==============================================================================================
# Function: test_section_canvas_paints_real_traffic_and_sector_without_error
# Description: Verifies section canvas paints real traffic and sector without error.
#
# Inputs:
#   qapp                : Qapp used by the test [QApplication].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_section_canvas_paints_real_traffic_and_sector_without_error(qapp):
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QImage, QPainter, QColor
    from src.gui.section_view import _ProfileCanvas, SectionData
    canvas = _ProfileCanvas()
    canvas.resize(700, 380)
    try:
        data = SectionData(
            length=100, flight_level=350,
            sectors=[sector(), sector('CONTEXT', primary=False, d0=40, d1=90)],
            aircraft=np.array([[20., 310.], [75., 380.]]),
            aircraft_highlighted=np.array([False, True]),
            trails=np.array([[0., 200.], [20., 310.]]),
            paths=np.array([[10., 270.], [35., 300.]]),
            inside_paths=np.array([[35., 300.], [50., 350.]]),
            markers=[(35., 300., '#059669')],
        )
        canvas.set_data(data)
        image = QImage(700, 380, QImage.Format.Format_ARGB32)
        image.fill(QColor('#ffffff'))
        painter = QPainter(image)
        try:
            canvas.render(painter, QPoint(0, 0))
        finally:
            painter.end()
        assert not image.isNull()
        assert image.pixelColor(250, 100) != QColor('#ffffff')
    finally:
        canvas.close()

# ==============================================================================================
# Function: test_separate_section_window_emits_closed_signal
# Description: Verifies separate section window emits closed signal.
#
# Inputs:
#   qapp                : Qapp used by the test [QApplication].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_separate_section_window_emits_closed_signal(qapp):
    from src.gui.section_view import SectionWindow
    window = SectionWindow()
    closed = []
    window.closed.connect(lambda: closed.append(True))
    window.close()
    assert closed == [True]