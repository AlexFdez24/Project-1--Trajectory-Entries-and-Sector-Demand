"""
python -m pytest tests/gui/ --run-gui -v
"""
import os
import sys
from importlib.util import find_spec
from pathlib import Path

import pytest

pytestmark = [
    pytest.mark.gui,
    pytest.mark.system,
    pytest.mark.skipif(find_spec("PySide6") is None, reason="PySide6 is not installed"),
]

# Linux CI workers have no graphical display. Qt's offscreen adapter suffices
# for widget/property tests but NOT for 3D/OpenGL or screenshot validation.
if sys.platform.startswith("linux") and not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

@pytest.fixture
def window():
    from PySide6 import QtWidgets
    from src.gui.main_window import MainWindow

    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication([])
    instance = MainWindow()
    yield instance
    instance.close()
    app.processEvents()


def test_initial_navigation_requires_loaded_data(window):
    assert window.pages.currentWidget() is window.files_page
    assert window.files_button.isChecked()
    assert window.overview_button.isHidden()
    assert window.entries_button.isHidden()
    assert window.export_button.isHidden()


def test_initial_inputs_match_documented_analysis_defaults(window):
    assert window.minimum_time_input.value() == 30
    assert window.reentry_time_input.value() == 60
    assert window.window_input.value() == 60
    assert window.step_input.value() == 5
    assert window.flight_level_input.value() == 350
    assert window.sector_map.map_2d is not None


def test_export_buttons_start_disabled_until_data_is_ready(window):
    assert not window.export_entries_button.isEnabled()
    assert not window.export_window_button.isEnabled()
    assert not window.export_demand_day_button.isEnabled()
    assert not window.export_demand_window_button.isEnabled()


def test_default_files_selects_all_required_inputs_without_loading(window):
    from src.gui.main_window import FILE_TYPES
    required = {key for key, (_, _, is_required) in FILE_TYPES.items() if is_required}
    data_dir = Path(__file__).resolve().parents[2] / "data"
    if not data_dir.exists():
        pytest.skip("Repository data/ directory is not available")
    window.load_default_files()
    assert required.issubset(window.file_paths)
    assert all(window.file_paths[key].exists() for key in required)
    assert not window._data_ready
