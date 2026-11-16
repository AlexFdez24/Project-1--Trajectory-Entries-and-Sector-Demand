from __future__ import annotations

from datetime import datetime, date, timedelta
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest

pytestmark = [pytest.mark.gui, pytest.mark.skipif(find_spec('PySide6') is None,
    reason='PySide6 is required for MainWindow tests')]

@pytest.fixture

# ==============================================================================================
# Function: logic
# Description: Provides a test helper for logic.
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
def logic():
    from src.gui.main_window import MainWindow
    return MainWindow

@pytest.mark.parametrize(('original', 'step', 'expected'), [
    (12, 5, 10), (17, 5, 15), (59, 15, 60), (1439, 60, 1439), (600, 5, 600)
])

# ==============================================================================================
# Function: test_step_changes_snap_current_time_consistently
# Description: Verifies step changes snap current time consistently.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#   original            : Original used by the test [int].
#   step                : Step used by the test [int].
#   expected            : Expected result used for comparison [int].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_step_changes_snap_current_time_consistently(logic, original, step, expected):
    slider = Mock()
    slider.value.return_value = original
    view = NS(time_slider=slider, update_time=Mock())
    logic.update_timeline_step(view, step)
    slider.setSingleStep.assert_called_once_with(step)
    slider.setPageStep.assert_called_once_with(step)
    if expected != original:
        slider.setValue.assert_called_once_with(expected)
        view.update_time.assert_not_called()
    else:
        view.update_time.assert_called_once_with(original)

@pytest.mark.parametrize(('minutes', 'step', 'exact', 'expected'), [
    (612, 5, False, 610), (612, 5, True, 612), (1439, 60, False, 1439),
    (0, 5, False, 0), (600, 10, False, 600),
])

# ==============================================================================================
# Function: test_time_label_and_step_snapping_preserve_exact_cos_event_when_requested
# Description: Verifies time label and step snapping preserve exact cos event when requested.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#   minutes             : Minutes used by the test [int].
#   step                : Step used by the test [int].
#   exact               : Exact used by the test [bool].
#   expected            : Expected result used for comparison [int].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_time_label_and_step_snapping_preserve_exact_cos_event_when_requested(logic, minutes, step, exact, expected):
    slider = Mock()
    view = NS(step_input=NS(value=lambda: step), _allow_exact_time=exact,
              time_slider=slider, time_label=Mock(), refresh_active_sectors=Mock())
    logic.update_time(view, minutes)
    view.time_label.setText.assert_called_once_with(f'{expected // 60:02d}:{expected % 60:02d}')
    if expected != minutes:
        slider.blockSignals.assert_any_call(True)
        slider.setValue.assert_called_once_with(expected)
        slider.blockSignals.assert_any_call(False)
    else:
        slider.setValue.assert_not_called()
    view.refresh_active_sectors.assert_called_once()

@pytest.mark.parametrize(('current', 'direction', 'expected'), [
    (0, -1, 0), (0, 1, 5), (1438, 1, 1439), (600, -2, 590)
])

# ==============================================================================================
# Function: test_single_step_navigation_clamps_day_boundaries
# Description: Verifies single step navigation clamps day boundaries.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#   current             : Current used by the test [int].
#   direction           : Direction used by the test [int].
#   expected            : Expected result used for comparison [int].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_single_step_navigation_clamps_day_boundaries(logic, current, direction, expected):
    slider = Mock()
    slider.value.return_value = current
    view = NS(step_input=NS(value=lambda: 5), time_slider=slider)
    logic.change_time(view, direction)
    slider.setValue.assert_called_once_with(expected)

@pytest.mark.parametrize(('current', 'step', 'expected'), [
    (0, 5, 5), (1430, 5, 1435), (1435, 5, 0),
    (1380, 30, 1410), (1410, 30, 0),
])

# ==============================================================================================
# Function: test_playback_advances_and_loops_without_changing_selected_date
# Description: Verifies playback advances and loops without changing selected date.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#   current             : Current used by the test [int].
#   step                : Step used by the test [int].
#   expected            : Expected result used for comparison [int].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_playback_advances_and_loops_without_changing_selected_date(logic, current, step, expected):
    slider = Mock()
    slider.value.return_value = current
    slider.maximum.return_value = 1439
    view = NS(step_input=NS(value=lambda: step), time_slider=slider)
    logic.advance_playback(view)
    slider.setValue.assert_called_once_with(expected)

# ==============================================================================================
# Function: test_playback_does_not_start_before_valid_entry_index
# Description: Verifies playback does not start before valid entry index.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_playback_does_not_start_before_valid_entry_index(logic):
    timer = Mock()
    timer.isActive.return_value = False
    view = NS(playback_timer=timer, _data_ready=False, entry_index=None)
    logic.toggle_playback(view)
    timer.start.assert_not_called()

# ==============================================================================================
# Function: test_playback_resets_at_day_end_then_stops_and_updates_map
# Description: Verifies playback resets at day end then stops and updates map.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_playback_resets_at_day_end_then_stops_and_updates_map(logic):
    timer = Mock()
    timer.isActive.return_value = False
    timer.interval.return_value = 1500
    slider = Mock()
    slider.maximum.return_value = 1439
    slider.value.return_value = 1435
    view = NS(playback_timer=timer, _data_ready=True, entry_index=object(),
              step_input=NS(value=lambda: 5), time_slider=slider,
              play_button=Mock(), sector_map=Mock(), stop_playback=Mock())
    logic.toggle_playback(view)
    slider.setValue.assert_called_once_with(0)
    timer.start.assert_called_once()
    view.sector_map.set_playback.assert_called_once_with(1500)
    timer.isActive.return_value = True
    logic.toggle_playback(view)
    view.stop_playback.assert_called_once()
    logic.stop_playback(view)
    timer.stop.assert_called_once()
    view.sector_map.set_playback.assert_called_with(0)

# ==============================================================================================
# Function: test_configuration_change_navigation_stops_playback_and_retains_exact_minute
# Description: Verifies configuration change navigation stops playback and retains exact minute.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_configuration_change_navigation_stops_playback_and_retains_exact_minute(logic):
    view = NS(stop_playback=Mock(), set_exact_time=Mock())
    logic.jump_to_configuration_change(view, 661)
    view.stop_playback.assert_called_once()
    view.set_exact_time.assert_called_once_with(661)

# ==============================================================================================
# Function: test_exact_time_sets_flag_during_signal_and_always_resets_even_on_error
# Description: Verifies exact time sets flag during signal and always resets even on error.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_exact_time_sets_flag_during_signal_and_always_resets_even_on_error(logic):
    slider = Mock()
    slider.value.return_value = 600
    view = NS(_allow_exact_time=False, time_slider=slider, update_time=Mock())

    def check_flag(value):
        assert view._allow_exact_time is True
    view.update_time.side_effect = check_flag
    logic.set_exact_time(view, 600)
    assert view._allow_exact_time is False
    view.update_time.side_effect = RuntimeError('signal failure')
    with pytest.raises(RuntimeError, match='signal failure'):
        logic.set_exact_time(view, 600)
    assert view._allow_exact_time is False

# ==============================================================================================
# Function: test_hotspot_navigation_restores_overview_and_original_exact_window
# Description: Verifies hotspot navigation restores overview and original exact window.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_hotspot_navigation_restores_overview_and_original_exact_window(logic):
    from PySide6.QtCore import QDate
    start = datetime(2016, 7, 28, 10, 31)
    view = NS(stop_playback=Mock(), date_input=Mock(), set_exact_time=Mock(),
              select_sector_from_map=Mock(), show_overview_page=Mock())
    logic.jump_to_hotspot(view, 'CORE', start)
    view.stop_playback.assert_called_once()
    view.date_input.setDate.assert_called_once_with(QDate(2016, 7, 28))
    view.set_exact_time.assert_called_once_with(631)
    view.select_sector_from_map.assert_called_once_with('CORE')
    view.show_overview_page.assert_called_once()

# ==============================================================================================
# Function: test_source_sector_selection_clears_search_only_if_row_is_hidden
# Description: Verifies source sector selection clears search only if row is hidden.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_source_sector_selection_clears_search_only_if_row_is_hidden(logic):
    from PySide6.QtWidgets import QTableWidget, QTableWidgetItem, QApplication
    app = QApplication.instance() or QApplication([])
    table = QTableWidget(2, 1)
    try:
        table.setItem(0, 0, QTableWidgetItem('CORE'))
        table.setItem(1, 0, QTableWidgetItem('HIGH'))
        view = NS(sector_table=table, sector_search=Mock())
        logic.select_sector_from_map(view, 'CORE')
        assert table.currentRow() == 0
        view.sector_search.clear.assert_not_called()
        table.setRowHidden(1, True)
        logic.select_sector_from_map(view, 'HIGH')
        view.sector_search.clear.assert_called_once()
        logic.select_sector_from_map(view, 'MISSING')
        assert view.sector_search.clear.call_count == 1
        logic.select_sector_from_entries(view, '')
        assert view.sector_search.clear.call_count == 1
    finally:
        table.deleteLater()
        app.processEvents()

@pytest.mark.parametrize(('hourly', 'minutes', 'expected'), [
    (40, 30, 20.), (0, 60, 0.), (45, 15, 11.25)
])

# ==============================================================================================
# Function: test_selected_window_capacity_proportional_to_hours
# Description: Verifies selected window capacity proportional to hours.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#   hourly              : Hourly used by the test [int].
#   minutes             : Minutes used by the test [int].
#   expected            : Expected result used for comparison [float].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_selected_window_capacity_proportional_to_hours(logic, hourly, minutes, expected):
    view = NS(capacity_by_sector={'CORE': hourly}, window_input=NS(value=lambda: minutes))
    assert logic.window_capacity(view, 'CORE') == pytest.approx(expected)
    assert logic.window_capacity(view, 'MISSING') is None

# ==============================================================================================
# Function: test_empty_map_notice_distinguishes_missing_cos_date_and_sector_level
# Description: Verifies empty map notice distinguishes missing cos date and sector level.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_empty_map_notice_distinguishes_missing_cos_date_and_sector_level(logic):
    when = datetime(2016, 7, 28, 10)
    view = NS(airspace=object(), selected_datetime=lambda: when,
              centre_input=NS(currentText=lambda: 'TESTACC'),
              flight_level_input=NS(value=lambda: 350),
              cos_dates_by_centre={'TESTACC': {date(2016, 7, 28)}},
              _active_sector_count=1, sector_table=NS(rowCount=lambda: 1),
              has_so6_traffic=Mock(return_value=True), window_bounds=lambda: (when, when+timedelta(minutes=30)),
              sector_map=Mock())
    logic.update_overview_empty_message(view)
    view.sector_map.set_empty_message.assert_called_with(None)
    view.cos_dates_by_centre.clear()
    logic.update_overview_empty_message(view)
    view.sector_map.set_empty_message.assert_called_with('No sectors available on this date')
    view.cos_dates_by_centre['TESTACC'] = {when.date()}
    view._active_sector_count = 0
    logic.update_overview_empty_message(view)
    assert 'No active sectors' in view.sector_map.set_empty_message.call_args.args[0]
    view._active_sector_count = 1
    view.sector_table = NS(rowCount=lambda: 0)
    logic.update_overview_empty_message(view)
    view.sector_map.set_empty_message.assert_called_with('No sectors available at FL350')

# ==============================================================================================
# Function: test_empty_map_notice_distinguishes_no_traffic_for_day_from_empty_window
# Description: Verifies empty map notice distinguishes no traffic for day from empty window.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_empty_map_notice_distinguishes_no_traffic_for_day_from_empty_window(logic):
    when = datetime(2016, 7, 28, 10)
    view = NS(airspace=object(), selected_datetime=lambda: when,
              centre_input=NS(currentText=lambda: 'All centres'), flight_level_input=NS(value=lambda: 350),
              cos_dates_by_centre={'TESTACC': {when.date()}}, _active_sector_count=1,
              sector_table=NS(rowCount=lambda: 2), sector_map=Mock(),
              window_bounds=lambda: (when, when+timedelta(minutes=30)), has_so6_traffic=Mock(side_effect=[False, True, False]))
    logic.update_overview_empty_message(view)
    view.sector_map.set_empty_message.assert_called_with('Sectors are available, but there is no SO6 traffic on this date')
    logic.update_overview_empty_message(view)
    view.sector_map.set_empty_message.assert_called_with('SO6 traffic exists on this date, but not in the selected time window')

# ====================================================================================================
# Function: test_configuration_timeline_caches_same_inputs_and_counts_unique_minutes
# Description: Verifies configuration timeline caches same inputs and counts unique minutes.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#   monkeypatch         : Pytest helper for replacing attributes during the test [pytest.MonkeyPatch].
#
# Outputs:
#   return              : Test function completion status [None].
# ====================================================================================================
def test_configuration_timeline_caches_same_inputs_and_counts_unique_minutes(logic, monkeypatch):
    from src.gui import main_window
    events = [NS(minute=600), NS(minute=600), NS(minute=661)]
    calculate = Mock(return_value=events)
    monkeypatch.setattr(main_window, 'configuration_changes', calculate)
    view = NS(airspace=object(), date_input=NS(date=lambda: NS(toPython=lambda: date(2016, 7, 28))),
              centre_input=NS(currentText=lambda: 'All centres'),
              flight_level_input=NS(value=lambda: 350), _timeline_key=None,
              configuration_timeline=Mock(), config_marker_label=Mock())
    logic.update_configuration_timeline(view)
    view.configuration_timeline.set_changes.assert_called_once_with(events)
    assert '(2)' in view.config_marker_label.setText.call_args.args[0]
    logic.update_configuration_timeline(view)
    assert calculate.call_count == 1
    assert calculate.call_args.kwargs['centre'] is None
    assert calculate.call_args.kwargs['flight_level'] == 350

# ====================================================================================================
# Function: test_daily_export_sampling_and_selected_window_use_different_time_sets
# Description: Verifies daily export sampling and selected window use different time sets.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#   monkeypatch         : Pytest helper for replacing attributes during the test [pytest.MonkeyPatch].
#
# Outputs:
#   return              : Test function completion status [None].
# ====================================================================================================
def test_daily_export_sampling_and_selected_window_use_different_time_sets(logic, monkeypatch):
    from src.gui import main_window
    sampling = Mock(return_value=['00:00', '00:05'])
    collect = Mock(return_value=['row1', 'row2'])
    monkeypatch.setattr(main_window, 'daily_sample_times', sampling)
    monkeypatch.setattr(main_window, 'collect_overview_demand_rows', collect)
    moment = datetime(2016, 7, 28, 10, 30)
    view = NS(selected_datetime=lambda: moment,
              centre_input=NS(currentText=lambda: 'TESTACC'), step_input=NS(value=lambda: 5),
              airspace='airspace', entry_index='index', capacity_by_sector={'CORE': 10},
              window_input=NS(value=lambda: 60), flight_level_input=NS(value=lambda: 350))
    assert logic._demand_export_rows(view, True) == ['row1', 'row2']
    assert collect.call_args.args[3] == ['00:00', '00:05']
    sampling.assert_called_once_with(moment.date(), 5)
    assert logic._demand_export_rows(view, False) == ['row1', 'row2']
    assert collect.call_args.args[3] == [moment]
    assert collect.call_args.kwargs['centre'] == 'TESTACC'

# ====================================================================================================
# Function: test_export_cancel_does_not_write_file_or_claim_success
# Description: Verifies export cancel does not write file or claim success.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#   monkeypatch         : Pytest helper for replacing attributes during the test [pytest.MonkeyPatch].
#
# Outputs:
#   return              : Test function completion status [None].
# ====================================================================================================
def test_export_cancel_does_not_write_file_or_claim_success(logic, monkeypatch):
    from src.gui import main_window
    save = Mock(return_value=('', ''))
    export = Mock()
    monkeypatch.setattr(main_window, 'QFileDialog', NS(getSaveFileName=save))
    monkeypatch.setattr(main_window, 'export_entries_csv', export)
    view = NS(entry_index=object(), entries=[object()], export_result_status=Mock())
    logic.export_all_entries(view)
    export.assert_not_called()
    view.export_result_status.setText.assert_not_called()

# ====================================================================================================
# Function: test_export_all_entries_includes_date_and_reports_actual_filename
# Description: Verifies export all entries includes date and reports actual filename.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#   monkeypatch         : Pytest helper for replacing attributes during the test [pytest.MonkeyPatch].
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ====================================================================================================
def test_export_all_entries_includes_date_and_reports_actual_filename(logic, monkeypatch, tmp_path):
    from src.gui import main_window
    path = tmp_path / 'all_entries.csv'
    save = Mock(return_value=(str(path), 'CSV'))
    export = Mock()
    monkeypatch.setattr(main_window, 'QFileDialog', NS(getSaveFileName=save))
    monkeypatch.setattr(main_window, 'export_entries_csv', export)
    entries = [object(), object()]
    view = NS(entry_index=object(), entries=entries, export_result_status=Mock())
    logic.export_all_entries(view)
    export.assert_called_once_with(entries, str(path), include_date=True)
    assert '2 entries' in view.export_result_status.setText.call_args.args[0]
    assert path.name in view.export_result_status.setText.call_args.args[0]

# ====================================================================================================
# Function: test_window_entry_export_uses_half_open_interval_and_preserves_date
# Description: Verifies window entry export uses half open interval and preserves date.
#
# Inputs:
#   logic               : Logic used by the test [MainWindow].
#   monkeypatch         : Pytest helper for replacing attributes during the test [pytest.MonkeyPatch].
#   tmp_path            : Temporary directory provided by pytest [Path].
#
# Outputs:
#   return              : Test function completion status [None].
# ====================================================================================================
def test_window_entry_export_uses_half_open_interval_and_preserves_date(logic, monkeypatch, tmp_path):
    from src.gui import main_window
    start = datetime(2016, 7, 28, 10)
    end = start + timedelta(minutes=30)
    entries = [NS(entry_time=start-timedelta(seconds=1)), NS(entry_time=start),
               NS(entry_time=end-timedelta(seconds=1)), NS(entry_time=end)]
    path = tmp_path / 'window.csv'
    export = Mock()
    monkeypatch.setattr(main_window, 'QFileDialog', NS(getSaveFileName=Mock(return_value=(str(path), 'CSV'))))
    monkeypatch.setattr(main_window, 'export_entries_csv', export)
    view = NS(entry_index=object(), window_bounds=lambda: (start, end), entries=entries,
              window_input=NS(value=lambda: 30), export_result_status=Mock())
    logic.export_window_entries(view)
    assert export.call_args.args[0] == entries[1:3]
    assert export.call_args.kwargs['include_date'] is True
    assert '2 entries' in view.export_result_status.setText.call_args.args[0]