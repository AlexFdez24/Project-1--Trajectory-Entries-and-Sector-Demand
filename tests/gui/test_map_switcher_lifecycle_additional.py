from __future__ import annotations

from importlib.util import find_spec
from types import SimpleNamespace as NS
from unittest.mock import Mock
from datetime import datetime, timedelta

import pytest

pytestmark = [pytest.mark.gui, pytest.mark.skipif(find_spec('PySide6') is None,
    reason='Qt is required for the map switcher tests')]

# ==============================================================================================
# Function: test_switcher_shutdown_is_idempotent_and_stops_both_maps
# Description: Verifies switcher shutdown is idempotent and stops both maps.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_switcher_shutdown_is_idempotent_and_stops_both_maps():
    from src.gui.map_switcher import SectorMapSwitcher
    view = NS(_shutting_down=False, _prewarm_timer=Mock(), options_menu=Mock(),
              map_2d=Mock(), map_3d=Mock())
    SectorMapSwitcher.shutdown(view)
    assert view._shutting_down
    view._prewarm_timer.stop.assert_called_once()
    view.map_2d.shutdown.assert_called_once()
    view.map_3d.shutdown.assert_called_once()
    SectorMapSwitcher.shutdown(view)
    assert view.map_2d.shutdown.call_count == view.map_3d.shutdown.call_count == 1

# ==============================================================================================
# Function: test_switcher_shutdown_works_without_ever_creating_a_3d_canvas
# Description: Verifies switcher shutdown works without ever creating a 3d canvas.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_switcher_shutdown_works_without_ever_creating_a_3d_canvas():
    from src.gui.map_switcher import SectorMapSwitcher
    view = NS(_shutting_down=False, _prewarm_timer=Mock(), options_menu=Mock(),
              map_2d=Mock(), map_3d=None)
    SectorMapSwitcher.shutdown(view)
    view.map_2d.shutdown.assert_called_once()
    assert view._shutting_down

# ====================================================================================================
# Function: test_switcher_dispose_after_close_removes_native_gl_only_at_later_stage
# Description: Verifies switcher dispose after close removes native gl only at later stage.
#
# Inputs:
#   monkeypatch         : Pytest helper for replacing attributes during the test [pytest.MonkeyPatch].
#
# Outputs:
#   return              : Test function completion status [None].
# ====================================================================================================
def test_switcher_dispose_after_close_removes_native_gl_only_at_later_stage(monkeypatch):
    from src.gui import map_switcher
    disposal = Mock()
    monkeypatch.setattr(map_switcher, 'delete_qt_object', disposal)
    view_3d, anchor = Mock(), Mock()
    view = NS(_shutting_down=True, map_2d=object(), map_3d=view_3d,
              _gl_surface_anchor=anchor, stack=Mock(), options_menu=Mock(), shutdown=Mock())
    map_switcher.SectorMapSwitcher.dispose_after_close(view)
    view.shutdown.assert_not_called()
    assert view.map_3d is None and view._gl_surface_anchor is None
    assert view.stack.removeWidget.call_count == 2
    assert disposal.call_count == 2
    assert disposal.call_args_list[0].args[0] is view_3d
    assert disposal.call_args_list[1].args[0] is anchor

# ==============================================================================================
# Function: test_switcher_prewarms_only_when_data_and_visible_view_are_ready
# Description: Verifies switcher prewarms only when data and visible view are ready.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_switcher_prewarms_only_when_data_and_visible_view_are_ready():
    from src.gui.map_switcher import SectorMapSwitcher
    view = NS(_shutting_down=False, isVisible=lambda: True, _last_sectors=None,
              map_3d=None, _prewarm_attempted=False, _prewarm_timer=Mock())
    SectorMapSwitcher._schedule_prewarm(view)
    view._prewarm_timer.start.assert_not_called()
    view._last_sectors = ([], 350, [])
    SectorMapSwitcher._schedule_prewarm(view)
    view._prewarm_timer.start.assert_called_once()
    view._prewarm_attempted = True
    SectorMapSwitcher._schedule_prewarm(view)
    assert view._prewarm_timer.start.call_count == 1

# ==============================================================================================
# Function: test_switcher_prewarm_preserves_initial_2d_fit_only_when_view_still_2d
# Description: Verifies switcher prewarm preserves initial 2d fit only when view still 2d.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_switcher_prewarm_preserves_initial_2d_fit_only_when_view_still_2d():
    from src.gui.map_switcher import SectorMapSwitcher
    view2d, view3d = Mock(), Mock()
    stack = Mock()
    stack.currentWidget.return_value = view2d
    view = NS(_shutting_down=False, isVisible=lambda: True, stack=stack,
              map_2d=view2d, map_3d=view3d, _last_sectors=([], 350, []))
    SectorMapSwitcher._restore_2d_fit_after_prewarm(view)
    view2d.fit_to_sectors.assert_called_once()
    stack.currentWidget.return_value = view3d
    SectorMapSwitcher._restore_2d_fit_after_prewarm(view)
    assert view2d.fit_to_sectors.call_count == 1

# ==============================================================================================
# Function: test_mode_change_to_2d_restores_previous_card_space_and_hides_3d_options
# Description: Verifies mode change to 2d restores previous card space and hides 3d options.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_mode_change_to_2d_restores_previous_card_space_and_hides_3d_options():
    from src.gui.map_switcher import SectorMapSwitcher
    two_d, three_d = Mock(), Mock()
    view = NS(map_2d=two_d, map_3d=three_d, options_menu=Mock(),
              options_button=Mock(), stack=Mock(), button_2d=Mock(),
              section_expanded_changed=NS(emit=Mock()), _card_reserved_px=170,
              osm_attribution_2d=Mock(), position_osm_attribution=Mock(),
              view_changed=NS(emit=Mock()))
    SectorMapSwitcher.show_2d(view)
    view.stack.setCurrentWidget.assert_called_once_with(two_d)
    two_d.set_card_reserved_space.assert_called_once_with(170)
    three_d.set_card_reserved_space.assert_called_once_with(0)
    view.section_expanded_changed.emit.assert_called_once_with(False)
    view.view_changed.emit.assert_called_once()

# ==============================================================================================
# Function: test_3d_creation_failure_returns_to_2d_without_changing_current_map
# Description: Verifies 3d creation failure returns to 2d without changing current map.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_creation_failure_returns_to_2d_without_changing_current_map():
    from src.gui.map_switcher import SectorMapSwitcher
    view = NS(map_3d=None, _prewarm_timer=Mock(), _create_3d=Mock(return_value=False),
              button_2d=Mock(), stack=Mock())
    SectorMapSwitcher.show_3d(view)
    view.button_2d.setChecked.assert_called_once_with(True)
    view.stack.setCurrentWidget.assert_not_called()

# ==============================================================================================
# Function: test_mode_change_to_3d_replays_card_space_and_hides_2d_attribution
# Description: Verifies mode change to 3d replays card space and hides 2d attribution.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_mode_change_to_3d_replays_card_space_and_hides_2d_attribution():
    from src.gui.map_switcher import SectorMapSwitcher
    two_d, three_d = Mock(), Mock()
    view = NS(map_2d=two_d, map_3d=three_d, _prewarm_timer=Mock(), stack=Mock(),
              button_3d=Mock(), section_expanded_changed=NS(emit=Mock()),
              is_section_expanded=lambda: True, options_button=Mock(),
              _card_reserved_px=220, osm_attribution_2d=Mock(), view_changed=NS(emit=Mock()))
    SectorMapSwitcher.show_3d(view)
    view.stack.setCurrentWidget.assert_called_once_with(three_d)
    two_d.set_card_reserved_space.assert_called_once_with(0)
    three_d.set_card_reserved_space.assert_called_once_with(220)
    view.section_expanded_changed.emit.assert_called_once_with(True)
    view.osm_attribution_2d.hide.assert_called_once()

# ==============================================================================================
# Function: test_new_sector_dataset_resets_selection_and_fans_out_to_both_maps
# Description: Verifies new sector dataset resets selection and fans out to both maps.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_new_sector_dataset_resets_selection_and_fans_out_to_both_maps():
    from src.gui.map_switcher import SectorMapSwitcher
    two_d, three_d = Mock(), Mock()
    context = [NS(name='NEAR')]
    view = NS(context_provider=lambda: context, _last_sectors=None,
              _schedule_prewarm=Mock(), _last_statuses={'CORE': 'warning'},
              _last_selected='CORE', _overlays_visible=False, map_2d=two_d, map_3d=three_d)
    sectors = [NS(name='CORE')]
    SectorMapSwitcher.set_sectors(view, sectors, 350)
    assert view._last_sectors == (sectors, 350, context)
    assert view._last_statuses == {} and view._last_selected is None
    assert view._overlays_visible
    assert three_d.set_sectors.call_args.args == (sectors, 350, context)
    assert two_d.set_sectors.call_args.args[:2] == (sectors, 350)
    three_d.set_sector_overlays_visible.assert_called_once_with(True)

# ==============================================================================================
# Function: test_switcher_forwards_copied_statuses_and_selected_sector_to_2d_and_3d
# Description: Verifies switcher forwards copied statuses and selected sector to 2d and 3d.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_switcher_forwards_copied_statuses_and_selected_sector_to_2d_and_3d():
    from src.gui.map_switcher import SectorMapSwitcher
    two_d, three_d = Mock(), Mock()
    view = NS(map_2d=two_d, map_3d=three_d, _last_statuses={}, _last_selected=None)
    statuses = {'CORE': 'warning'}
    SectorMapSwitcher.set_sector_statuses(view, statuses)
    statuses['CORE'] = 'overloaded'
    assert view._last_statuses == {'CORE': 'warning'}
    SectorMapSwitcher.highlight_sector(view, 'CORE')
    assert view._last_selected == 'CORE'
    two_d.highlight_sector.assert_called_once_with('CORE')
    three_d.highlight_sector.assert_called_once_with('CORE')

# ==============================================================================================
# Function: test_entry_data_and_playback_are_forwarded_to_both_map_states
# Description: Verifies entry data and playback are forwarded to both map states.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_entry_data_and_playback_are_forwarded_to_both_map_states():
    from src.gui.map_switcher import SectorMapSwitcher
    when = datetime(2016, 7, 28, 10)
    three_d = Mock()
    view = NS(map_3d=three_d, _last_entries=None, _playback_interval_ms=0)
    entries = [object()]
    SectorMapSwitcher.show_entries(view, 'CORE', entries, when, when + timedelta(minutes=30))
    entries.clear()
    assert len(view._last_entries[1]) == 1
    assert three_d.show_entries.call_args.args == view._last_entries
    SectorMapSwitcher.set_playback(view, 1250)
    assert view._playback_interval_ms == 1250
    three_d.set_playback.assert_called_once_with(1250)

@pytest.mark.parametrize('in_3d', [False, True])

# ==============================================================================================
# Function: test_reserved_card_area_is_applied_only_to_visible_map
# Description: Verifies reserved card area is applied only to visible map.
#
# Inputs:
#   in_3d               : In 3d used by the test [bool].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_reserved_card_area_is_applied_only_to_visible_map(in_3d):
    from src.gui.map_switcher import SectorMapSwitcher
    two_d, three_d = Mock(), Mock()
    view = NS(map_2d=two_d, map_3d=three_d, is_3d=lambda: in_3d,
              position_osm_attribution=Mock(), _card_reserved_px=0)
    SectorMapSwitcher.set_card_reserved_space(view, 180)
    assert view._card_reserved_px == 180
    if in_3d:
        two_d.set_card_reserved_space.assert_called_with(0)
        three_d.set_card_reserved_space.assert_called_with(180)
    else:
        two_d.set_card_reserved_space.assert_called_with(180)
        three_d.set_card_reserved_space.assert_called_with(0)

# ==============================================================================================
# Function: test_3d_expanded_section_is_false_when_switcher_is_2d
# Description: Verifies 3d expanded section is false when switcher is 2d.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_expanded_section_is_false_when_switcher_is_2d():
    from src.gui.map_switcher import SectorMapSwitcher
    view = NS(is_3d=lambda: False, map_3d=Mock())
    assert SectorMapSwitcher.is_section_expanded(view) is False
    view.is_3d = lambda: True
    view.map_3d.section_view.expand_button.isChecked.return_value = True
    assert SectorMapSwitcher.is_section_expanded(view) is True