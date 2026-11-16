from __future__ import annotations

import os
import sys
from importlib.util import find_spec

import pytest

if sys.platform.startswith('linux') and not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
pytestmark = [pytest.mark.gui, pytest.mark.skipif(find_spec('PySide6') is None, reason='PySide6 unavailable')]

@pytest.fixture

# ==============================================================================================
# Function: window
# Description: Provides a test helper for window.
#
# Outputs:
#   return              : Value produced by the helper [Generator].
# ==============================================================================================
def window():
    from PySide6.QtWidgets import QApplication
    from src.gui.main_window import MainWindow
    app = QApplication.instance() or QApplication([])
    w = MainWindow()
    try:
        yield w
    finally:
        w.close()
        app.processEvents()

# ==============================================================================================
# Function: test_navigation_switches_to_expected_pages_without_data
# Description: Verifies navigation switches to expected pages without data.
#
# Inputs:
#   window              : Window used by the test [MainWindow].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_navigation_switches_to_expected_pages_without_data(window):
    window.set_data_navigation_visible(True)
    window.show_overview_page()
    assert window.pages.currentWidget() is window.overview_page
    window.show_entries_page()
    assert window.pages.currentWidget() is window.entries_page
    window.show_export_page()
    assert window.pages.currentWidget() is window.export_page
    window.show_files_page()
    assert window.pages.currentWidget() is window.files_page

# ==============================================================================================
# Function: test_required_file_counter_changes_without_loading_data
# Description: Verifies required file counter changes without loading data.
#
# Inputs:
#   window              : Window used by the test [MainWindow].
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_required_file_counter_changes_without_loading_data(window, tmp_path):
    from src.gui.main_window import FILE_TYPES
    required = [k for k, (_, _, is_required) in FILE_TYPES.items() if is_required]
    window.file_paths.clear()
    window.update_files_status()
    assert window.files_status.text().startswith('0 / ')
    window.file_paths[required[0]] = tmp_path / 'chosen.are'
    window.update_files_status()
    assert window.files_status.text().startswith('1 / ')
    assert not window._data_ready

# ==============================================================================================
# Function: test_loading_disables_and_restores_input_actions
# Description: Verifies loading disables and restores input actions.
#
# Inputs:
#   window              : Window used by the test [MainWindow].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_loading_disables_and_restores_input_actions(window):
    window.set_loading_state(True)
    assert not window.load_button.isEnabled()
    assert not window.default_files_button.isEnabled()
    assert all(not button.isEnabled() for button in window.browse_buttons.values())
    window.set_loading_state(False)
    assert window.load_button.isEnabled()
    assert window.default_files_button.isEnabled()
    assert all(button.isEnabled() for button in window.browse_buttons.values())

# ==============================================================================================
# Function: test_overview_search_is_case_insensitive
# Description: Verifies overview search is case insensitive.
#
# Inputs:
#   window              : Window used by the test [MainWindow].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_overview_search_is_case_insensitive(window):
    from PySide6.QtWidgets import QTableWidgetItem
    table = window.sector_table
    table.setRowCount(2)
    table.setItem(0, 0, QTableWidgetItem('LEC_CORE'))
    table.setItem(1, 0, QTableWidgetItem('LEC_HIGH'))
    window.filter_sector_table('  core  ')
    assert not table.isRowHidden(0)
    assert table.isRowHidden(1)
    window.filter_sector_table('')
    assert not table.isRowHidden(0) and not table.isRowHidden(1)

# ==============================================================================================
# Function: test_hourly_capacity_scales_to_selected_window
# Description: Verifies hourly capacity scales to selected window.
#
# Inputs:
#   window              : Window used by the test [MainWindow].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_hourly_capacity_scales_to_selected_window(window):
    window.capacity_by_sector = {'CORE': 40}
    window.window_input.setValue(30)
    assert window.window_capacity('CORE') == pytest.approx(20)
    assert window.window_capacity('UNDEFINED') is None
    window.window_input.setValue(60)
    assert window.window_capacity('CORE') == pytest.approx(40)

# ==============================================================================================
# Function: test_so6_interval_overlap_uses_half_open_boundaries
# Description: Verifies so6 interval overlap uses half open boundaries.
#
# Inputs:
#   window              : Window used by the test [MainWindow].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_so6_interval_overlap_uses_half_open_boundaries(window):
    from tests.conftest import at
    window.traffic_start_times = [at(10), at(10, 30)]
    window.traffic_end_times = [at(10, 15), at(10, 50)]
    assert not window.has_so6_traffic(at(9, 30), at(10))
    assert window.has_so6_traffic(at(10), at(10, 15))
    assert not window.has_so6_traffic(at(10, 15), at(10, 30))
    assert window.has_so6_traffic(at(10, 30), at(10, 31))
    assert not window.has_so6_traffic(at(10, 50), at(11))
    assert not window.has_so6_traffic(at(11), at(11))

# ==============================================================================================
# Function: test_selected_time_and_window_bounds_match_controls
# Description: Verifies selected time and window bounds match controls.
#
# Inputs:
#   window              : Window used by the test [MainWindow].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_selected_time_and_window_bounds_match_controls(window):
    from datetime import datetime, timedelta
    window.time_slider.setValue(630)
    window.window_input.setValue(30)
    dt = window.selected_datetime()
    assert dt.hour == 10 and dt.minute == 30
    assert window.window_bounds() == (dt, dt + timedelta(minutes=30))

# ==============================================================================================
# Function: test_capacity_format_and_table_alignment_are_consistent
# Description: Verifies capacity format and table alignment are consistent.
#
# Inputs:
#   window              : Window used by the test [MainWindow].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_capacity_format_and_table_alignment_are_consistent(window):
    from PySide6.QtCore import Qt
    from src.gui.main_window import centered_table_item, format_capacity
    assert format_capacity(None) == '-'
    assert format_capacity(12) == '12'
    assert format_capacity(12.5) == '12.5'
    assert format_capacity(12.56) == '12.6'
    item = centered_table_item('12.5')
    assert item.textAlignment() & Qt.AlignmentFlag.AlignHCenter

# ==============================================================================================
# Function: test_map_switcher_keeps_2d_state_and_resets_empty_notice
# Description: Verifies map switcher keeps 2d state and resets empty notice.
#
# Inputs:
#   window              : Window used by the test [MainWindow].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_map_switcher_keeps_2d_state_and_resets_empty_notice(window):
    switcher = window.sector_map
    assert not switcher.is_3d()
    assert switcher.current_view() is switcher.map_2d
    switcher.set_sector_statuses({'CORE': 'warning'})
    assert switcher._last_statuses == {'CORE': 'warning'}
    switcher.highlight_sector('CORE')
    assert switcher._last_selected == 'CORE'
    switcher.set_sector_overlays_visible(False)
    assert switcher._overlays_visible is False
    switcher.set_playback(1000)
    assert switcher._playback_interval_ms == 1000
    switcher.set_card_reserved_space(180)
    assert switcher._card_reserved_px == 180
    switcher.set_card_reserved_space(0)
    assert switcher._card_reserved_px == 0
    switcher.set_empty_message('No sectors at selected level')
    assert switcher.empty_message_label.text() == 'No sectors at selected level'
    assert not switcher.empty_message_label.isHidden()
    switcher.set_empty_message(None)
    assert switcher.empty_message_label.isHidden()
    switcher.show_2d()
    assert switcher.button_2d.isChecked()