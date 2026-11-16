from __future__ import annotations

import csv
import os
import sys
from importlib.util import find_spec
from types import SimpleNamespace

import pytest

if sys.platform.startswith('linux') and not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
pytestmark = [pytest.mark.gui, pytest.mark.system,
              pytest.mark.skipif(find_spec('PySide6') is None, reason='PySide6 unavailable')]

# ====================================================================================================
# Function: test_files_to_gui_to_csv_workflow
# Description: Verifies files to gui to csv workflow.
#
# Inputs:
#   synthetic_files     : Synthetic files used by the test [dict[str, Path]].
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#   tmp_path            : Temporary directory provided by pytest [Path].
#   monkeypatch         : Pytest helper for replacing attributes during the test [pytest.MonkeyPatch].
#
# Outputs:
#   return              : Test function completion status [None].
# ====================================================================================================
def test_files_to_gui_to_csv_workflow(synthetic_files, synthetic_pipeline, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    import src.gui.main_window as gui_module

    app = QApplication.instance() or QApplication([])
    window = gui_module.MainWindow()
    try:
        worker_calls = []
        monkeypatch.setattr(window, 'start_entry_calculation', lambda: worker_calls.append(True))
        monkeypatch.setattr(gui_module, 'QMessageBox', SimpleNamespace(
            critical=lambda *args: pytest.fail(f'Unexpected GUI load error: {args[2]}'),
            warning=lambda *args: pytest.fail(f'Unexpected GUI load warning: {args[2]}'),
        ))
        window.file_paths.update(synthetic_files)
        window.load_data()
        assert window._data_ready
        assert worker_calls == [True]
        assert len(window.trajectories) == 6
        assert len(window.airspace.elementary_sectors) == 2
        assert 'TESTACC' in [window.centre_input.itemText(i) for i in range(window.centre_input.count())]
        assert window.pages.currentWidget() is window.overview_page
        assert '6 trajectories loaded' in window.airspace_status.toolTip()

        window.entries_calculated(synthetic_pipeline['entries'])
        assert len(window.entries) == 4
        assert window.entry_index is not None
        assert window.export_entries_button.isEnabled()
        assert window.export_demand_window_button.isEnabled()

        window.centre_input.setCurrentText('TESTACC')
        window.flight_level_input.setValue(300)
        window.time_slider.setValue(600)
        window.window_input.setValue(30)
        window.refresh_active_sectors()
        names = [window.sector_table.item(row, 0).text()
                 for row in range(window.sector_table.rowCount())]
        assert names == ['CORE']
        window.refresh_entry_counts()
        assert window.sector_table.item(0, 1).text() == '1'
        assert window.sector_table.item(0, 2).text() == '1'

        output = tmp_path / 'selected.csv'
        monkeypatch.setattr(gui_module, 'QFileDialog', SimpleNamespace(
            getSaveFileName=lambda *args: (str(output), 'CSV files (*.csv)')))
        window.export_window_entries()
        with output.open(newline='', encoding='utf-8') as stream:
            rows = list(csv.DictReader(stream, delimiter=';'))
        assert len(rows) == 1
        assert rows[0]['Trajectory'] == '1'
        assert rows[0]['Sector'] == 'CORE'
        assert rows[0]['Date'] == '2016-07-28'

        output = tmp_path / 'demand.csv'
        monkeypatch.setattr(gui_module, 'QFileDialog', SimpleNamespace(
            getSaveFileName=lambda *args: (str(output), 'CSV files (*.csv)')))
        window.export_window_demand()
        with output.open(newline='', encoding='utf-8') as stream:
            rows = list(csv.DictReader(stream, delimiter=';'))
        assert len(rows) == 1
        assert rows[0]['Sector'] == 'CORE'
        assert rows[0]['Entries'] == '1'
        assert rows[0]['Overloaded'] == 'NO'
    finally:
        app.processEvents()
        window.close()
        app.processEvents()