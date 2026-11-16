from __future__ import annotations

import os
import sys
from datetime import timedelta
from importlib.util import find_spec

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
# Function: test_cos_timeline_groups_events_and_snaps_to_nearest_marker
# Description: Verifies cos timeline groups events and snaps to nearest marker.
#
# Inputs:
#   qapp                : Qapp used by the test [QApplication].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_cos_timeline_groups_events_and_snaps_to_nearest_marker(qapp):
    from src.gui.gui_analysis import ConfigurationTimeline
    from src.services.analysis_features import ConfigurationChange
    timeline = ConfigurationTimeline()
    timeline.resize(720, 60)
    change_a = ConfigurationChange(600, 'TESTACC', 'A', 'B', ('CORE',), ())
    change_b = ConfigurationChange(600, 'OTHER', None, 'X', ('HIGH',), ())
    change_c = ConfigurationChange(900, 'TESTACC', 'B', 'C', (), ('CORE',))
    try:
        timeline.set_changes([change_a, change_b, change_c])
        assert len(timeline.by_minute[600]) == 2
        assert timeline._nearest(timeline._x(600)) == 600
        assert timeline._nearest(timeline._x(900)) == 900
        assert timeline._nearest(-50) is None
        assert 'CORE' in change_a.summary
        timeline.set_changes([])
        assert timeline._nearest(300) is None
    finally:
        timeline.close()

# ==============================================================================================
# Function: test_cos_timeline_draws_markers_with_painter
# Description: Verifies cos timeline draws markers with painter.
#
# Inputs:
#   qapp                : Qapp used by the test [QApplication].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_cos_timeline_draws_markers_with_painter(qapp):
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QImage, QPainter
    from src.gui.gui_analysis import ConfigurationTimeline
    from src.services.analysis_features import ConfigurationChange
    widget = ConfigurationTimeline()
    widget.resize(800, 60)
    try:
        widget.set_changes([ConfigurationChange(660, 'TESTACC', 'EARLY', 'LATE', (), ('CORE',))])
        target = QImage(800, 60, QImage.Format.Format_ARGB32)
        target.fill(0xffffffff)
        painter = QPainter(target)
        try:
            widget.render(painter, QPoint(0, 0))
        finally:
            painter.end()
        assert not target.isNull()
        assert target.pixel(0, 15) != target.pixel(int(widget._x(660)), 15)
    finally:
        widget.close()

# ==============================================================================================
# Function: test_hotspot_table_displays_exact_values_and_marks_overload
# Description: Verifies hotspot table displays exact values and marks overload.
#
# Inputs:
#   qapp                : Qapp used by the test [QApplication].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_hotspot_table_displays_exact_values_and_marks_overload(qapp):
    from src.gui.gui_analysis import HotspotExplorerDialog
    from src.services.analysis_features import Hotspot
    from tests.conftest import at
    hits = [
        Hotspot('CORE', at(10), at(10, 30), 3, 2.0),
        Hotspot('HIGH', at(11), at(11, 30), 1, 4.0),
    ]
    dialog = HotspotExplorerDialog(hits)
    try:
        assert dialog.table.rowCount() == 2
        assert dialog.table.columnCount() == 6
        assert dialog.table.item(0, 0).text() == 'CORE'
        assert dialog.table.item(0, 3).text() == '3'
        assert dialog.table.item(0, 4).text() == '2'
        assert dialog.table.item(0, 5).text() == '150%'
        assert dialog.table.item(0, 5).font().bold()
        assert dialog.table.item(1, 5).text() == '25%'
        dialog.table.selectRow(1)
        dialog._update_selected_row_font()
        assert dialog.table.item(1, 0).font().bold()
        assert not dialog.table.item(0, 0).font().bold()
    finally:
        dialog.close()

# ==============================================================================================
# Function: test_hotspot_jump_emits_selected_window_not_an_approximation
# Description: Verifies hotspot jump emits selected window not an approximation.
#
# Inputs:
#   qapp                : Qapp used by the test [QApplication].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_hotspot_jump_emits_selected_window_not_an_approximation(qapp):
    from src.gui.gui_analysis import HotspotExplorerDialog
    from src.services.analysis_features import Hotspot
    from tests.conftest import at
    hits = [Hotspot('CORE', at(10, 15), at(10, 45), 5, 2.5)]
    dialog = HotspotExplorerDialog(hits)
    events = []
    dialog.hotspot_selected.connect(lambda name, start: events.append((name, start)))
    try:
        dialog.jump_to(-1)
        dialog.jump_to(5)
        assert events == []
        dialog.jump_to(0)
        assert events == [('CORE', at(10, 15))]
    finally:
        dialog.close()

# ==============================================================================================
# Function: test_empty_hotspot_dialog_disables_jump_button
# Description: Verifies empty hotspot dialog disables jump button.
#
# Inputs:
#   qapp                : Qapp used by the test [QApplication].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_empty_hotspot_dialog_disables_jump_button(qapp):
    from PySide6.QtWidgets import QPushButton
    from src.gui.gui_analysis import HotspotExplorerDialog
    dialog = HotspotExplorerDialog([])
    try:
        assert dialog.table.rowCount() == 0
        jump = next(btn for btn in dialog.findChildren(QPushButton)
                    if btn.text() == 'Go to selected window')
        assert not jump.isEnabled()
    finally:
        dialog.close()