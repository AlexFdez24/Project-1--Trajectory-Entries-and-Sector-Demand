from __future__ import annotations

from importlib.util import find_spec
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

pytestmark = [pytest.mark.gui, pytest.mark.skipif(
    any(find_spec(x) is None for x in ('PySide6', 'pyqtgraph', 'OpenGL')),
    reason='PySide6, pyqtgraph and PyOpenGL are required')]

# ==============================================================================================
# Function: test_3d_levels_respect_unlimited_ceiling
# Description: Verifies 3d levels respect unlimited ceiling.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_levels_respect_unlimited_ceiling():
    from src.gui.gui_3d import DISPLAY_CEILING, UNLIMITED_LEVEL, display_top, level_text
    assert display_top(100, 350) == 350
    assert level_text(350) == 'FL350'
    assert level_text(UNLIMITED_LEVEL) == 'UNL'
    assert display_top(350, UNLIMITED_LEVEL) >= DISPLAY_CEILING
    assert display_top(DISPLAY_CEILING + 30, UNLIMITED_LEVEL) >= DISPLAY_CEILING + 50

# ==============================================================================================
# Function: test_3d_line_conversion_preserves_each_adjacent_segment
# Description: Verifies 3d line conversion preserves each adjacent segment.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_line_conversion_preserves_each_adjacent_segment():
    from src.gui.gui_3d import _pairs
    assert _pairs(np.array([[0., 0., 0.]])).shape == (0, 3)
    path = np.array([[0., 0., 0.], [1., 2., 3.], [4., 5., 6.]])
    np.testing.assert_allclose(_pairs(path), [path[0], path[1], path[1], path[2]])

@pytest.mark.parametrize('helper', ['_set_lines', '_set_points'])

# ==============================================================================================
# Function: test_3d_empty_geometry_is_hidden_instead_of_sent_to_opengl
# Description: Verifies 3d empty geometry is hidden instead of sent to opengl.
#
# Inputs:
#   helper              : Helper used by the test [str].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_empty_geometry_is_hidden_instead_of_sent_to_opengl(helper):
    from src.gui import gui_3d
    item = Mock()
    getattr(gui_3d, helper)(item, np.zeros((0, 3)), width=2)
    item.setVisible.assert_called_once_with(False)
    item.setData.assert_not_called()

@pytest.mark.parametrize('helper', ['_set_lines', '_set_points'])

# ==============================================================================================
# Function: test_3d_nonempty_geometry_is_sent_to_opengl
# Description: Verifies 3d nonempty geometry is sent to opengl.
#
# Inputs:
#   helper              : Helper used by the test [str].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_nonempty_geometry_is_sent_to_opengl(helper):
    from src.gui import gui_3d
    item = Mock()
    points = np.ones((2, 3))
    getattr(gui_3d, helper)(item, points, width=2)
    item.setData.assert_called_once()
    np.testing.assert_array_equal(item.setData.call_args.kwargs['pos'], points)
    item.setVisible.assert_called_once_with(True)

# ==============================================================================================
# Function: test_3d_cached_geometry_uses_identity_and_flight_level_layer
# Description: Verifies 3d cached geometry uses identity and flight level layer.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_cached_geometry_uses_identity_and_flight_level_layer():
    from src.gui.gui_3d import _SectorGeometry
    volume = object()
    low = SimpleNamespace(contains_level=lambda fl: 0 <= fl < 200, footprint='LOW')
    high = SimpleNamespace(contains_level=lambda fl: 200 <= fl < 400, footprint='HIGH')
    geometry = _SectorGeometry((volume,), [low, high], None, [], None, (0., 0., 1., 1.),
                               0, 400, (0., 0.), 400)
    assert geometry.matches([volume])
    assert not geometry.matches([object()])
    assert geometry.footprint_at(200) == 'HIGH'
    assert geometry.footprint_at(400) is None

# ==============================================================================================
# Function: test_3d_view_state_keeps_selections_isolated
# Description: Verifies 3d view state keeps selections isolated.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_view_state_keeps_selections_isolated():
    from src.gui.gui_3d import _ViewState
    a, b = _ViewState(), _ViewState()
    a.statuses['CORE'] = 'overloaded'
    a.primary.append('CORE')
    assert not b.statuses and not b.primary
    assert a.overlays_visible and b.overlays_visible

# ==============================================================================================
# Function: test_camera_distance_is_clamped_at_min_and_max_without_gl_context
# Description: Verifies camera distance is clamped at min and max without gl context.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_camera_distance_is_clamped_at_min_and_max_without_gl_context():
    from src.gui.gui_3d import _SceneCanvas
    canvas = SimpleNamespace(zoom_limits=(12., 165.))
    assert _SceneCanvas.limited_distance(canvas, 1.) == 12.
    assert _SceneCanvas.limited_distance(canvas, 500.) == 165.
    assert _SceneCanvas.limited_distance(canvas, 80.) == 80.
    canvas.zoom_limits = None
    assert _SceneCanvas.limited_distance(canvas, 500.) == 500.

# ==============================================================================================
# Function: test_camera_zoom_rejects_invalid_factors_and_preserves_limits
# Description: Verifies camera zoom rejects invalid factors and preserves limits.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_camera_zoom_rejects_invalid_factors_and_preserves_limits():
    from src.gui.gui_3d import _SceneCanvas
    updates = []
    canvas = SimpleNamespace(opts={'distance': 100.}, zoom_limits=(12., 165.),
                             camera_changed=SimpleNamespace(emit=Mock()))
    canvas.limited_distance = lambda value: _SceneCanvas.limited_distance(canvas, value)
    canvas.setCameraPosition = lambda *, distance: updates.append(distance)
    for factor in (0., -1., float('nan')):
        _SceneCanvas.zoom_by_factor(canvas, factor)
    assert updates == []
    _SceneCanvas.zoom_by_factor(canvas, 100.)
    assert updates == [165.]
    canvas.camera_changed.emit.assert_called_once()

# ==============================================================================================
# Function: test_3d_state_rejects_duplicate_context_and_copies_statuses
# Description: Verifies 3d state rejects duplicate context and copies statuses.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_state_rejects_duplicate_context_and_copies_statuses():
    from src.gui.gui_3d import SectorMap3DView, _ViewState
    primary = SimpleNamespace(name='CORE')
    another = SimpleNamespace(name='NEIGHBOUR')
    flags = []
    view = SimpleNamespace(state=_ViewState(), mark_dirty=lambda *args: flags.extend(args))
    SectorMap3DView.set_sectors(view, [primary], 350, [primary, another])
    assert view.state.primary == [primary]
    assert view.state.context == [another]
    assert view.state.flight_level == 350
    assert {'sectors', 'colors', 'labels'} <= set(flags)
    statuses = {'CORE': 'warning'}
    SectorMap3DView.set_sector_statuses(view, statuses)
    statuses['CORE'] = 'overloaded'
    assert view.state.statuses['CORE'] == 'warning'
    SectorMap3DView.highlight_sector(view, 'CORE')
    assert view.state.selected == 'CORE'
    SectorMap3DView.set_sector_overlays_visible(view, False)
    assert view.state.overlays_visible is False

# ==============================================================================================
# Function: test_3d_expanded_section_covers_canvas_and_restores_splitter
# Description: Verifies 3d expanded section covers canvas and restores splitter.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_expanded_section_covers_canvas_and_restores_splitter():
    from src.gui.gui_3d import SectorMap3DView
    canvas, splitter = Mock(), Mock()
    splitter.height.return_value = 500
    view = SimpleNamespace(canvas=canvas, splitter=splitter)
    SectorMap3DView.set_section_expanded(view, True)
    canvas.setVisible.assert_called_with(False)
    splitter.setSizes.assert_not_called()
    SectorMap3DView.set_section_expanded(view, False)
    canvas.setVisible.assert_called_with(True)
    splitter.setSizes.assert_called_once_with([250, 250])

# ==============================================================================================
# Function: test_closing_floating_card_keeps_the_3d_camera_unchanged
# Description: Verifies closing floating card keeps the 3d camera unchanged.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_closing_floating_card_keeps_the_3d_camera_unchanged():
    from src.gui.gui_3d import SectorMap3DView
    timer = Mock()
    view = SimpleNamespace(reserved_right_px=200, _card_camera_timer=timer,
                           _card_camera_pending=True)
    SectorMap3DView.set_card_reserved_space(view, 0)
    assert view.reserved_right_px == 0
    assert view._card_camera_pending is False
    timer.stop.assert_called_once()
    timer.start.assert_not_called()

# ==============================================================================================
# Function: test_3d_entry_window_change_updates_highlighted_traffic_time
# Description: Verifies 3d entry window change updates highlighted traffic time.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_entry_window_change_updates_highlighted_traffic_time():
    from datetime import datetime, timedelta
    from src.gui.gui_3d import SectorMap3DView, _ViewState
    start = datetime(2016, 7, 28, 10)
    view = SimpleNamespace(state=_ViewState(), playback_interval_ms=0,
                           stop_animation=Mock(), mark_dirty=Mock())
    entry = object()
    SectorMap3DView.show_entries(view, 'CORE', [entry], start, start + timedelta(minutes=30))
    assert view.state.window == (start, start + timedelta(minutes=30))
    assert view.state.entries == [entry]
    assert view.state.traffic_time == start
    view.stop_animation.assert_called_once()
    view.mark_dirty.assert_called_with('traffic', 'flights')
    SectorMap3DView.show_entries(view, None, [entry], start, start + timedelta(minutes=30))
    assert view.state.entries == []

# ==============================================================================================
# Function: test_3d_playback_disabled_stops_interpolation
# Description: Verifies 3d playback disabled stops interpolation.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_playback_disabled_stops_interpolation():
    from src.gui.gui_3d import SectorMap3DView
    view = SimpleNamespace(playback_interval_ms=1000, stop_animation=Mock())
    SectorMap3DView.set_playback(view, -50)
    assert view.playback_interval_ms == 0
    view.stop_animation.assert_called_once()
    SectorMap3DView.set_playback(view, 2000)
    assert view.playback_interval_ms == 2000
    view.stop_animation.assert_called_once()

# ==============================================================================================
# Function: test_3d_end_of_animation_commits_target_time
# Description: Verifies 3d end of animation commits target time.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_end_of_animation_commits_target_time():
    from datetime import datetime, timedelta
    from src.gui.gui_3d import SectorMap3DView, _ViewState
    start = datetime(2016, 7, 28, 10)
    target = start + timedelta(minutes=5)
    timer = Mock()
    view = SimpleNamespace(animation_timer=timer, state=_ViewState(),
                           animation=(start, target, 500.), mark_dirty=Mock())
    SectorMap3DView.stop_animation(view)
    assert view.state.traffic_time == target
    assert view.animation is None
    timer.stop.assert_called_once()
    view.mark_dirty.assert_called_once_with('traffic')

# ==============================================================================================
# Function: test_3d_section_requires_two_distinct_ground_points
# Description: Verifies 3d section requires two distinct ground points.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_section_requires_two_distinct_ground_points():
    from src.gui.gui_3d import SectorMap3DView, _ViewState
    from src.services.scene_3d import SectionLine
    view = SimpleNamespace(
        state=_ViewState(),
        ground_hit=Mock(side_effect=[(0., 0.), (0.1, 0.1), (25., 0.)]),
        draw_section_line=Mock(), update_status_text=Mock(), mark_dirty=Mock(),
        section_cache={'cached': 1}, section_button=Mock(), canvas=Mock(),
        section_window=None, section_view=Mock(), splitter=Mock(),
    )
    view.section_view.isHidden.return_value = True
    view.splitter.height.return_value = 600
    for _ in range(2):
        SectorMap3DView.section_click(view, None)
    assert view.state.section is None
    assert view.state.section_start == (0., 0.)
    SectorMap3DView.section_click(view, None)
    assert isinstance(view.state.section, SectionLine)
    assert view.state.section_start is None
    assert view.section_cache == {}
    view.section_button.setChecked.assert_called_once_with(False)
    view.section_view.show.assert_called_once()
    view.splitter.setSizes.assert_called_once_with([300, 300])
    view.mark_dirty.assert_called_with('section', 'labels')