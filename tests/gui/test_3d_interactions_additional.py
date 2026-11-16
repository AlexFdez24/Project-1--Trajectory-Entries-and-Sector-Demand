from __future__ import annotations

from datetime import datetime, timedelta
from importlib.util import find_spec
from types import SimpleNamespace as NS
from unittest.mock import Mock

import numpy as np
import pytest
from shapely.geometry import box

pytestmark = [pytest.mark.gui, pytest.mark.skipif(
    any(find_spec(name) is None for name in ('PySide6', 'pyqtgraph', 'OpenGL')),
    reason='Qt, pyqtgraph and PyOpenGL are needed for 3D tests',
)]

# ==============================================================================================
# Function: test_zoom_reference_ignores_invalid_distances_and_reclamps_valid_fit
# Description: Verifies zoom reference ignores invalid distances and reclamps valid fit.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_zoom_reference_ignores_invalid_distances_and_reclamps_valid_fit():
    from src.gui.gui_3d import _SceneCanvas, MIN_ZOOM_DISTANCE_FACTOR, MAX_ZOOM_DISTANCE_FACTOR
    view = NS(zoom_limits=None, _clamp_zoom=Mock())
    for invalid in (0, -4, float('nan'), float('inf')):
        _SceneCanvas.set_zoom_reference(view, invalid)
    assert view.zoom_limits is None
    view._clamp_zoom.assert_not_called()
    _SceneCanvas.set_zoom_reference(view, 100.0)
    assert view.zoom_limits == pytest.approx((100 * MIN_ZOOM_DISTANCE_FACTOR, 100 * MAX_ZOOM_DISTANCE_FACTOR))
    view._clamp_zoom.assert_called_once()

@pytest.mark.parametrize(('original', 'bounds', 'expected'), [
    (1.0, (12.0, 160.0), 12.0),
    (200.0, (12.0, 160.0), 160.0),
    (55.0, (12.0, 160.0), None),
])

# ==============================================================================================
# Function: test_camera_clamp_changes_distance_only_when_outside_limits
# Description: Verifies camera clamp changes distance only when outside limits.
#
# Inputs:
#   original            : Original used by the test [float].
#   bounds              : Bounds used by the test [tuple[float]].
#   expected            : Expected result used for comparison [float].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_camera_clamp_changes_distance_only_when_outside_limits(original, bounds, expected):
    from src.gui.gui_3d import _SceneCanvas
    view = NS(opts={'distance': original}, zoom_limits=bounds, setCameraPosition=Mock())
    view.limited_distance = lambda x: _SceneCanvas.limited_distance(view, x)
    _SceneCanvas._clamp_zoom(view)
    if expected is None:
        view.setCameraPosition.assert_not_called()
    else:
        view.setCameraPosition.assert_called_once_with(distance=expected)

@pytest.mark.parametrize(('kind', 'pixels', 'angles', 'expected_steps'), [
    ('mouse', (0, 0), (0, 120), 1.0),
    ('mouse', (0, 48), (0, 120), 1.0),
    ('trackpad', (0, 48), (0, 120), 2.0),
    ('none', (0, 24), (0, 0), 1.0),
    ('none', (0, 0), (0, 0), 0.0),
])

# ==============================================================================================
# Function: test_wheel_supports_mouse_and_trackpad_without_changing_fov
# Description: Verifies wheel supports mouse and trackpad without changing fov.
#
# Inputs:
#   kind                : Kind used by the test [str].
#   pixels              : Pixels used by the test [tuple[int]].
#   angles              : Angles used by the test [tuple[int]].
#   expected_steps      : Expected steps used by the test [float].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_wheel_supports_mouse_and_trackpad_without_changing_fov(kind, pixels, angles, expected_steps):
    from src.gui.gui_3d import _SceneCanvas, QInputDevice
    device = None if kind == 'none' else NS(type=lambda: (
        QInputDevice.DeviceType.TouchPad if kind == 'trackpad' else QInputDevice.DeviceType.Mouse
    ))
    event = NS(
        pixelDelta=lambda: NS(x=lambda: pixels[0], y=lambda: pixels[1]),
        angleDelta=lambda: NS(x=lambda: angles[0], y=lambda: angles[1]),
        device=lambda: device, accept=Mock(),
    )
    view = NS(zoom_by_factor=Mock())
    _SceneCanvas.wheelEvent(view, event)
    event.accept.assert_called_once()
    if expected_steps:
        view.zoom_by_factor.assert_called_once_with(pytest.approx(1.18 ** -expected_steps))
    else:
        view.zoom_by_factor.assert_not_called()

# ==============================================================================================
# Function: test_3d_mouse_hover_and_right_button_pan_have_different_behaviour
# Description: Verifies 3d mouse hover and right button pan have different behaviour.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_mouse_hover_and_right_button_pan_have_different_behaviour():
    from src.gui.gui_3d import _SceneCanvas, Qt
    from PySide6.QtCore import QPointF
    pos = QPointF(50, 60)
    view = NS(hovered=NS(emit=Mock()), pan=Mock(), camera_changed=NS(emit=Mock()), mousePos=QPointF(20, 25))
    hover = NS(buttons=lambda: Qt.MouseButton.NoButton, position=lambda: pos)
    _SceneCanvas.mouseMoveEvent(view, hover)
    view.hovered.emit.assert_called_once_with(pos)
    view.pan.assert_not_called()
    drag = NS(buttons=lambda: Qt.MouseButton.RightButton, position=lambda: pos)
    _SceneCanvas.mouseMoveEvent(view, drag)
    view.pan.assert_called_once_with(30.0, 35.0, 0, relative='view-upright')
    view.camera_changed.emit.assert_called_once()

# ==============================================================================================
# Function: test_terrain_bounds_use_zoom_and_are_none_before_any_request
# Description: Verifies terrain bounds use zoom and are none before any request.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_terrain_bounds_use_zoom_and_are_none_before_any_request():
    from src.gui.gui_3d import _TerrainTiles
    view = NS(area=None)
    assert _TerrainTiles.mercator_bounds(view) is None
    view.area = (3, 1, 2, 3, 5)
    assert _TerrainTiles.mercator_bounds(view) == pytest.approx((1/8, 2/8, 4/8, 6/8))

# ==============================================================================================
# Function: test_terrain_download_queue_enforces_six_in_flight_limit_and_deduplicates
# Description: Verifies terrain download queue enforces six in flight limit and deduplicates.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_terrain_download_queue_enforces_six_in_flight_limit_and_deduplicates():
    from src.gui.gui_3d import _TerrainTiles
    view = NS(_is_shutting_down=False, pending={}, queue=list(range(9)), requested={1, 2}, _download=Mock())
    view._download.side_effect = lambda key: view.pending.__setitem__(key, key)
    _TerrainTiles._request_next(view)
    assert view._download.call_count == 6
    assert 1 not in [call.args[0] for call in view._download.call_args_list]
    assert 2 not in [call.args[0] for call in view._download.call_args_list]
    assert len(view.pending) == 6
    view._is_shutting_down = True
    _TerrainTiles._request_next(view)
    assert view._download.call_count == 6

# ==============================================================================================
# Function: test_terrain_shutdown_cancels_all_pending_requests_and_is_idempotent
# Description: Verifies terrain shutdown cancels all pending requests and is idempotent.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_terrain_shutdown_cancels_all_pending_requests_and_is_idempotent():
    from src.gui.gui_3d import _TerrainTiles
    reply = Mock()
    view = NS(_is_shutting_down=False, _notify=Mock(), queue=[(1, 2, 3)],
              pending={reply: (1, 2, 3)}, requested={(1, 2, 3)})
    _TerrainTiles.shutdown(view)
    assert view._is_shutting_down
    assert not view.queue and not view.pending and not view.requested
    reply.abort.assert_called_once()
    reply.deleteLater.assert_called_once()
    _TerrainTiles.shutdown(view)
    reply.abort.assert_called_once()

# ==============================================================================================
# Function: test_terrain_finished_reply_after_shutdown_is_deleted_and_not_requeued
# Description: Verifies terrain finished reply after shutdown is deleted and not requeued.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_terrain_finished_reply_after_shutdown_is_deleted_and_not_requeued():
    from src.gui.gui_3d import _TerrainTiles
    reply = Mock()
    view = NS(_is_shutting_down=True, _request_next=Mock())
    _TerrainTiles._finished(view, reply)
    reply.deleteLater.assert_called_once()
    view._request_next.assert_not_called()

# ==============================================================================================
# Function: test_setting_new_trajectories_invalidates_old_gl_and_traffic_caches
# Description: Verifies setting new trajectories invalidates old gl and traffic caches.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_setting_new_trajectories_invalidates_old_gl_and_traffic_caches():
    from src.gui.gui_3d import SectorMap3DView
    item = NS(mesh_item=object(), edge_item=object())
    canvas = Mock(zoom_limits=(10, 100))
    view = NS(trajectories=[], traffic=object(), stop_animation=Mock(), clear_section=Mock(),
              projection=object(), geometry_cache={'CORE': object()}, fitted_bounds=(1, 2, 3, 4),
              canvas=canvas, ground_key=object(), terrain_versions={'a': 1},
              sector_items={'CORE': item}, mark_dirty=Mock())
    new = [object(), object()]
    SectorMap3DView.set_trajectories(view, new)
    assert view.trajectories == new and view.traffic is None
    assert view.projection is None and view.fitted_bounds is None
    assert view.geometry_cache == {} and view.sector_items == {} and view.terrain_versions == {}
    assert view.canvas.zoom_limits is None
    assert canvas.removeItem.call_count == 2
    view.stop_animation.assert_called_once()
    view.clear_section.assert_called_once()
    assert 'traffic' in view.mark_dirty.call_args.args

# ==============================================================================================
# Function: test_3d_card_open_reframes_deferred_and_close_does_not_reframe_camera
# Description: Verifies 3d card open reframes deferred and close does not reframe camera.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_card_open_reframes_deferred_and_close_does_not_reframe_camera():
    from src.gui.gui_3d import SectorMap3DView
    timer = Mock()
    view = NS(reserved_right_px=0, _card_camera_timer=timer, _card_camera_pending=False)
    SectorMap3DView.set_card_reserved_space(view, 200)
    assert view._card_camera_pending and view.reserved_right_px == 200
    timer.start.assert_called_once_with(0)
    SectorMap3DView.set_card_reserved_space(view, 200)
    timer.start.assert_called_once()
    SectorMap3DView.set_card_reserved_space(view, 0)
    assert not view._card_camera_pending and view.reserved_right_px == 0
    timer.stop.assert_called_once()

@pytest.mark.parametrize(('visible', 'width', 'height', 'called'), [
    (False, 800, 400, False), (True, 10, 400, False), (True, 800, 400, True)
])

# ==============================================================================================
# Function: test_deferred_card_reframe_only_runs_with_laid_out_visible_canvas
# Description: Verifies deferred card reframe only runs with laid out visible canvas.
#
# Inputs:
#   visible             : Visible used by the test [bool].
#   width               : Width used by the test [int].
#   height              : Height used by the test [int].
#   called              : Called used by the test [bool].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_deferred_card_reframe_only_runs_with_laid_out_visible_canvas(visible, width, height, called):
    from src.gui.gui_3d import SectorMap3DView
    view = NS(isVisible=lambda: visible, canvas=NS(width=lambda: width, height=lambda: height,
                                                 opts={'elevation': 0., 'azimuth': 270.}),
              fit_camera=Mock(), _card_camera_pending=True)
    SectorMap3DView._fit_card_after_layout(view)
    if called:
        view.fit_camera.assert_called_once_with(elevation=0., azimuth=270.)
        assert not view._card_camera_pending
    else:
        view.fit_camera.assert_not_called()
        assert view._card_camera_pending

# ==============================================================================================
# Function: test_3d_angle_controls_support_horizontal_view_and_preserve_azimuth
# Description: Verifies 3d angle controls support horizontal view and preserve azimuth.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_angle_controls_support_horizontal_view_and_preserve_azimuth():
    from src.gui.gui_3d import SectorMap3DView
    canvas = NS(opts={'azimuth': 240.}, setCameraPosition=Mock(), camera_changed=NS(emit=Mock()))
    view = NS(canvas=canvas)
    SectorMap3DView.set_view_angle(view, 0, preserve_azimuth=True)
    canvas.setCameraPosition.assert_called_with(elevation=0, azimuth=240.)
    SectorMap3DView.set_view_angle(view, 90)
    canvas.setCameraPosition.assert_called_with(elevation=90, azimuth=-90.)
    assert canvas.camera_changed.emit.call_count == 2

# ==============================================================================================
# Function: test_zoom_buttons_share_camera_factor_without_touching_sector_geometry
# Description: Verifies zoom buttons share camera factor without touching sector geometry.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_zoom_buttons_share_camera_factor_without_touching_sector_geometry():
    from src.gui.gui_3d import SectorMap3DView
    canvas = NS(zoom_by_factor=Mock())
    view = NS(canvas=canvas)
    SectorMap3DView.zoom_in(view)
    SectorMap3DView.zoom_out(view)
    assert [c.args[0] for c in canvas.zoom_by_factor.call_args_list] == pytest.approx([1/1.18, 1.18])

@pytest.mark.parametrize('visible', [True, False])

# ==============================================================================================
# Function: test_dirty_flags_queue_repaint_only_when_view_is_visible
# Description: Verifies dirty flags queue repaint only when view is visible.
#
# Inputs:
#   visible             : Visible used by the test [bool].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_dirty_flags_queue_repaint_only_when_view_is_visible(visible):
    from src.gui.gui_3d import SectorMap3DView
    view = NS(dirty=set(), isVisible=lambda: visible, update_timer=Mock())
    SectorMap3DView.mark_dirty(view, 'colors', 'traffic', 'colors')
    assert view.dirty == {'colors', 'traffic'}
    assert view.update_timer.start.call_count == int(visible)

# ==============================================================================================
# Function: test_3d_partial_update_queues_retained_when_hidden
# Description: Verifies 3d partial update queues retained when hidden.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_partial_update_queues_retained_when_hidden():
    from src.gui.gui_3d import SectorMap3DView
    view = NS(dirty={'colors'}, isVisible=lambda: False, update_colors=Mock())
    SectorMap3DView.apply_updates(view)
    assert view.dirty == {'colors'}
    view.update_colors.assert_not_called()

# ==============================================================================================
# Function: test_3d_full_update_refreshes_dependents_and_clears_dirty_flags
# Description: Verifies 3d full update refreshes dependents and clears dirty flags.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_full_update_refreshes_dependents_and_clears_dirty_flags():
    from src.gui.gui_3d import SectorMap3DView, _ViewState
    item = NS(mesh_item=Mock(), edge_item=Mock())
    methods = ['update_sectors', 'update_ground', 'update_level_plane', 'update_colors',
               'update_traffic', 'update_flights', 'update_labels', 'update_scale',
               'update_section', 'update_status_text']
    view = NS(dirty={'sectors'}, isVisible=lambda: True, projection=object(),
              state=_ViewState(), sector_items={'CORE': item}, canvas=Mock(),
              **{method: Mock() for method in methods})
    SectorMap3DView.apply_updates(view)
    assert view.dirty == set()
    assert all(getattr(view, method).call_count == 1 for method in methods)
    item.mesh_item.setVisible.assert_called_once_with(True)
    item.edge_item.setVisible.assert_called_once_with(True)
    view.canvas.update.assert_called_once()

# ==============================================================================================
# Function: test_all_levels_switches_context_volume_visibility_without_changing_primary
# Description: Verifies all levels switches context volume visibility without changing primary.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_all_levels_switches_context_volume_visibility_without_changing_primary():
    from src.gui.gui_3d import SectorMap3DView, _ViewState
    state = _ViewState(primary=[1], context=[2, 3])
    view = NS(state=state, all_levels_input=NS(isChecked=lambda: False))
    assert SectorMap3DView.displayed_sectors(view) == [1]
    view.all_levels_input = NS(isChecked=lambda: True)
    assert SectorMap3DView.displayed_sectors(view) == [1, 2, 3]
    assert state.primary == [1]

# ==============================================================================================
# Function: test_3d_projection_is_not_created_for_empty_volumes_and_is_cached_once_built
# Description: Verifies 3d projection is not created for empty volumes and is cached once built.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_projection_is_not_created_for_empty_volumes_and_is_cached_once_built():
    from src.gui.gui_3d import SectorMap3DView
    view = NS(projection=None)
    SectorMap3DView.ensure_projection(view, [NS(volumes=[NS(polygon=box(0, 0, 1, 1).difference(box(0, 0, 1, 1)))])])
    assert view.projection is None
    volume = NS(polygon=box(0, 0, 60, 60))
    SectorMap3DView.ensure_projection(view, [NS(volumes=[volume])])
    projection = view.projection
    assert projection is not None
    assert projection.reference_latitude == pytest.approx(0.5)
    SectorMap3DView.ensure_projection(view, [])
    assert view.projection is projection

# ==============================================================================================
# Function: test_3d_status_style_prioritises_selection_and_fades_unselected_primary
# Description: Verifies 3d status style prioritises selection and fades unselected primary.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_status_style_prioritises_selection_and_fades_unselected_primary():
    from src.gui.gui_3d import SectorMap3DView, _ViewState, CONTEXT_STYLE, SELECTED_STYLES, STATUS_STYLES, UNSELECTED_FADE
    state = _ViewState(primary=[NS(name='CORE'), NS(name='NEAR')], selected=None,
                       statuses={'CORE': 'overloaded'})
    view = NS(state=state)
    assert SectorMap3DView.style_for(view, 'CONTEXT') == CONTEXT_STYLE
    assert SectorMap3DView.style_for(view, 'CORE') == STATUS_STYLES['overloaded']
    state.selected = 'CORE'
    assert SectorMap3DView.style_for(view, 'CORE') == SELECTED_STYLES['overloaded']
    faded = SectorMap3DView.style_for(view, 'NEAR')
    assert faded.fill_alpha == pytest.approx(STATUS_STYLES[None].fill_alpha * UNSELECTED_FADE)

# ================================================================================================
# Function: test_3d_ground_rectangle_scales_margin_without_changing_existing_scene_bounds
# Description: Verifies 3d ground rectangle scales margin without changing existing scene bounds.
#
# Outputs:
#   return              : Test function completion status [None].
# ================================================================================================
def test_3d_ground_rectangle_scales_margin_without_changing_existing_scene_bounds():
    from src.gui.gui_3d import SectorMap3DView
    view = NS(scene_bounds=None)
    assert SectorMap3DView.ground_rectangle(view) is None
    view.scene_bounds = (10., 20., 20., 25.)
    assert SectorMap3DView.ground_rectangle(view, 0.1) == pytest.approx((9., 19., 21., 26.))
    assert view.scene_bounds == (10., 20., 20., 25.)

# ==============================================================================================
# Function: test_vertical_scale_resets_mesh_and_edge_transforms_consistently
# Description: Verifies vertical scale resets mesh and edge transforms consistently.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_vertical_scale_resets_mesh_and_edge_transforms_consistently():
    from src.gui.gui_3d import SectorMap3DView
    item = Mock()
    view = NS(vertical_scale=lambda: 12.5)
    SectorMap3DView.scale_item(view, item)
    item.resetTransform.assert_called_once()
    item.scale.assert_called_once_with(1.0, 1.0, 12.5)
    mesh, edge, other = Mock(), Mock(), Mock()
    view.scaled_items = [other]
    view.sector_items = {'CORE': NS(mesh_item=mesh, edge_item=edge)}
    view.scale_item = lambda element: SectorMap3DView.scale_item(view, element)
    SectorMap3DView.update_scale(view)
    assert all(x.resetTransform.call_count == 1 for x in (mesh, edge, other))

# ====================================================================================================
# Function: test_section_rectangles_cache_by_geometry_identity_not_only_sector_name
# Description: Verifies section rectangles cache by geometry identity not only sector name.
#
# Inputs:
#   monkeypatch         : Pytest helper for replacing attributes during the test [pytest.MonkeyPatch].
#
# Outputs:
#   return              : Test function completion status [None].
# ====================================================================================================
def test_section_rectangles_cache_by_geometry_identity_not_only_sector_name(monkeypatch):
    from src.gui import gui_3d
    layer = NS(footprint='footprint', bottom_level=200, top_level=300)
    geometry = NS(layers=[layer])
    different = NS(layers=[layer])
    line = object()
    calculations = Mock(return_value=[(0, 5, 200, 300)])
    monkeypatch.setattr(gui_3d, 'section_rectangles', calculations)
    view = NS(section_cache={})
    first = gui_3d.SectorMap3DView.section_sector_rectangles(view, 'CORE', geometry, line)
    second = gui_3d.SectorMap3DView.section_sector_rectangles(view, 'CORE', geometry, line)
    assert first == second
    calculations.assert_called_once()
    gui_3d.SectorMap3DView.section_sector_rectangles(view, 'CORE', different, line)
    assert calculations.call_count == 2

@pytest.mark.parametrize('visible', [False, True])

# ==============================================================================================
# Function: test_3d_clear_section_resets_both_section_and_partial_selection
# Description: Verifies 3d clear section resets both section and partial selection.
#
# Inputs:
#   visible             : Visible used by the test [bool].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_clear_section_resets_both_section_and_partial_selection(visible):
    from src.gui.gui_3d import SectorMap3DView, _ViewState
    state = _ViewState()
    state.section = object()
    state.section_start = (10., 20.)
    view = NS(state=state, section_cache={'CORE': 1}, set_section_window=Mock(),
              section_view=Mock(), canvas=Mock(), section_button=Mock(),
              section_line_item=object(), draw_section_line=Mock(), mark_dirty=Mock())
    SectorMap3DView.clear_section(view)
    assert view.state.section is None and view.state.section_start is None
    assert view.section_cache == {}
    view.set_section_window.assert_called_once_with(False)
    view.section_view.hide.assert_called_once()
    view.canvas.setVisible.assert_called_once_with(True)
    view.draw_section_line.assert_called_once()

# ==============================================================================================
# Function: test_canvas_click_emits_only_primary_sector_outside_section_mode
# Description: Verifies canvas click emits only primary sector outside section mode.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_canvas_click_emits_only_primary_sector_outside_section_mode():
    from src.gui.gui_3d import SectorMap3DView
    view = NS(section_button=NS(isChecked=lambda: False), pick=Mock(return_value=('CONTEXT', False)),
              section_click=Mock(), sector_clicked=NS(emit=Mock()))
    SectorMap3DView.canvas_clicked(view, object())
    view.sector_clicked.emit.assert_not_called()
    view.pick.return_value = ('CORE', True)
    SectorMap3DView.canvas_clicked(view, object())
    view.sector_clicked.emit.assert_called_once_with('CORE')
    view.section_button = NS(isChecked=lambda: True)
    SectorMap3DView.canvas_clicked(view, 'point')
    view.section_click.assert_called_once_with('point')
    assert view.sector_clicked.emit.call_count == 1

# ==============================================================================================
# Function: test_3d_hover_rubber_band_and_normal_hover_are_exclusive
# Description: Verifies 3d hover rubber band and normal hover are exclusive.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_hover_rubber_band_and_normal_hover_are_exclusive():
    from src.gui.gui_3d import SectorMap3DView, _ViewState
    state = _ViewState(section_start=(1., 2.))
    view = NS(state=state, section_button=NS(isChecked=lambda: True),
              ground_hit=Mock(return_value=(3., 4.)), draw_section_line=Mock(),
              hover_timer=Mock(), hover_position=None)
    SectorMap3DView.canvas_hovered(view, 'mouse')
    view.draw_section_line.assert_called_once_with((3., 4.))
    view.hover_timer.start.assert_not_called()
    view.section_button = NS(isChecked=lambda: False)
    SectorMap3DView.canvas_hovered(view, 'mouse')
    assert view.hover_position == 'mouse'
    view.hover_timer.start.assert_called_once()

# ====================================================================================================
# Function: test_picking_skips_hidden_overlays_and_prefers_primary_3d_volumes
# Description: Verifies picking skips hidden overlays and prefers primary 3d volumes.
#
# Inputs:
#   monkeypatch         : Pytest helper for replacing attributes during the test [pytest.MonkeyPatch].
#
# Outputs:
#   return              : Test function completion status [None].
# ====================================================================================================
def test_picking_skips_hidden_overlays_and_prefers_primary_3d_volumes(monkeypatch):
    from src.gui import gui_3d
    primary = NS(sector_name='CORE')
    context = NS(sector_name='CONTEXT')
    view = NS(sector_items={'CORE': NS(geometry=NS(pick_volumes=[primary])),
                            'CONTEXT': NS(geometry=NS(pick_volumes=[context]))},
              state=gui_3d._ViewState(primary=[NS(name='CORE')]),
              canvas=NS(ray=lambda position: (np.zeros(3), np.ones(3))),
              vertical_scale=lambda: 10.)
    view.state.overlays_visible = False
    assert gui_3d.SectorMap3DView.pick(view, None) is None
    view.state.overlays_visible = True
    seen = []

# ==============================================================================================
# Function: fake_pick
# Description: Provides a test helper for fake pick.
#
# Inputs:
#   origin              : Origin used by the test [np.ndarray].
#   direction           : Direction used by the test [np.ndarray].
#   volumes             : Volumes used by the test [list[PickVolume]].
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
    def fake_pick(origin, direction, volumes):
        seen.append([v.sector_name for v in volumes])
        return (volumes[0], 1.0) if volumes else None
    monkeypatch.setattr(gui_3d, 'pick_volume', fake_pick)
    assert gui_3d.SectorMap3DView.pick(view, None) == ('CORE', True)
    assert seen == [['CORE']]

# ==============================================================================================
# Function: test_stopping_3d_animation_without_pending_animation_only_stops_timer
# Description: Verifies stopping 3d animation without pending animation only stops timer.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_stopping_3d_animation_without_pending_animation_only_stops_timer():
    from src.gui.gui_3d import SectorMap3DView, _ViewState
    state = _ViewState()
    view = NS(animation=None, animation_timer=Mock(), state=state, mark_dirty=Mock())
    SectorMap3DView.stop_animation(view)
    view.animation_timer.stop.assert_called_once()
    view.mark_dirty.assert_not_called()

# ===============================================================================================
# Function: test_section_projection_preserves_flight_levels_without_inventing_new_points
# Description: Verifies section projection preserves flight levels without inventing new points.
#
# Outputs:
#   return              : Test function completion status [None].
# ===============================================================================================
def test_section_projection_preserves_flight_levels_without_inventing_new_points():
    from src.gui.gui_3d import SectorMap3DView
    from src.services.scene_3d import SceneProjection
    projection = SceneProjection(0, 0)
    view = NS(projection=projection)
    coordinates = np.array([[0., 0., 250.], [30., 20., 350.]])
    section = SectorMap3DView.section_points(view, coordinates)
    assert section.shape == (2, 3)
    np.testing.assert_array_equal(section[:, 2], coordinates[:, 2])
    rendered = SectorMap3DView.scene_points(view, coordinates[:, 0], coordinates[:, 1], coordinates[:, 2])
    assert rendered.dtype == np.float32 and rendered.shape == (2, 3)
    np.testing.assert_allclose(rendered[:, 2], projection.z(coordinates[:, 2]), rtol=1e-6)

# ==============================================================================================
# Function: test_3d_traffic_hidden_when_no_valid_time_or_visibility_filter
# Description: Verifies 3d traffic hidden when no valid time or visibility filter.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_traffic_hidden_when_no_valid_time_or_visibility_filter():
    from src.gui.gui_3d import SectorMap3DView, _ViewState
    view = NS(state=_ViewState(), traffic_input=NS(isChecked=lambda: False),
              traffic_item=Mock(), trail_item=Mock(), section_traffic=object(),
              section_trails=np.ones((2, 3)))
    SectorMap3DView.update_traffic(view)
    assert view.traffic_count == 0 and view.section_traffic is None
    assert view.section_trails.shape == (0, 3)
    view.traffic_item.setVisible.assert_called_once_with(False)
    view.trail_item.setVisible.assert_called_once_with(False)

# ==============================================================================================
# Function: test_3d_traffic_highlights_only_flights_entering_selected_sector
# Description: Verifies 3d traffic highlights only flights entering selected sector.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_traffic_highlights_only_flights_entering_selected_sector():
    from src.gui.gui_3d import SectorMap3DView, _ViewState
    when = datetime(2016, 7, 28, 10)
    snapshot = NS(longitude=np.array([0., 0.5, 100.]),
                  latitude=np.array([0., 0.5, 100.]),
                  flight_level=np.array([300., 350., 400.]),
                  flight_identifiers=np.array([1, 2, 3]))
    traffic = NS(positions_at=Mock(return_value=snapshot))
    view = NS(state=_ViewState(entries=[NS(flight_identifier=2)], traffic_time=when),
              traffic_input=NS(isChecked=lambda: True),
              flights_input=NS(isChecked=lambda: True),
              trails_input=NS(isChecked=lambda: False),
              traffic_index=lambda: traffic, wide_ground_rectangle=lambda: (-1, -1, 1, 1),
              scene_points=lambda x, y, z: np.column_stack((x, y, z)),
              traffic_item=Mock(), trail_item=Mock())
    SectorMap3DView.update_traffic(view)
    assert view.traffic_count == 2
    assert view.section_traffic[3].tolist() == [False, True, False]
    args = view.traffic_item.setData.call_args.kwargs
    assert args['pos'].shape == (2, 3)
    np.testing.assert_array_equal(args['size'], [4.5, 8.0])
    view.trail_item.setVisible.assert_called_once_with(False)

# ==============================================================================================
# Function: test_3d_traffic_trails_filter_by_newer_point_and_show_only_visible_pairs
# Description: Verifies 3d traffic trails filter by newer point and show only visible pairs.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_traffic_trails_filter_by_newer_point_and_show_only_visible_pairs():
    from src.gui.gui_3d import SectorMap3DView, _ViewState
    when = datetime(2016, 7, 28, 10)
    snapshot = NS(longitude=np.array([0.]), latitude=np.array([0.]),
                  flight_level=np.array([300.]), flight_identifiers=np.array([1]))
    pairs = np.array([[-2., 0., 300.], [0., 0., 300.],
                      [0., 0., 300.], [10., 10., 300.]])
    traffic = NS(positions_at=lambda t: snapshot, trails_at=Mock(return_value=pairs))
    projection = NS(xy=lambda x, y: (np.asarray(x), np.asarray(y)))
    view = NS(state=_ViewState(traffic_time=when), traffic_input=NS(isChecked=lambda: True),
              flights_input=NS(isChecked=lambda: False), trails_input=NS(isChecked=lambda: True),
              traffic_index=lambda: traffic, wide_ground_rectangle=lambda: (-1, -1, 1, 1),
              scene_points=lambda x, y, z: np.column_stack((x, y, z)),
              traffic_item=Mock(), trail_item=Mock(), projection=projection)
    SectorMap3DView.update_traffic(view)
    assert view.traffic_count == 1
    assert view.section_trails.shape == (4, 3)
    assert view.trail_item.setData.call_args.kwargs['pos'].shape == (2, 3)

# ==============================================================================================
# Function: test_3d_selected_flight_draws_entry_exit_markers_and_keeps_section_route
# Description: Verifies 3d selected flight draws entry exit markers and keeps section route.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_selected_flight_draws_entry_exit_markers_and_keeps_section_route():
    from src.gui.gui_3d import SectorMap3DView, _ViewState
    start = datetime(2016, 7, 28, 10)
    entry = NS(flight_identifier=17, entry_time=start, exit_time=start + timedelta(minutes=5))
    trajectory = np.array([[0., 0., 300.], [1., 0., 320.], [2., 0., 330.]])
    traffic = NS(path=Mock(return_value=trajectory))
    projection = NS(xy=lambda lon, lat: (np.asarray(lon), np.asarray(lat)),
                    z=lambda fl: np.asarray(fl) / 100.)
    view = NS(state=_ViewState(selected='CORE', entries=[entry]),
              flights_input=NS(isChecked=lambda: True), traffic_index=lambda: traffic,
              projection=projection, path_item=Mock(), inside_item=Mock(), marker_item=Mock())
    view.section_points = lambda path: SectorMap3DView.section_points(view, path)
    view.scene_points = lambda lon, lat, level: SectorMap3DView.scene_points(view, lon, lat, level)
    SectorMap3DView.update_flights(view)
    assert view.flight_count == 1
    assert len(view.section_paths) == 2
    assert len(view.section_markers) == 2
    assert view.path_item.setData.call_args.kwargs['pos'].shape == (4, 3)
    assert view.inside_item.setData.call_args.kwargs['pos'].shape == (4, 3)
    assert view.marker_item.setData.call_args.kwargs['pos'].shape == (2, 3)
    assert traffic.path.call_count == 2

# ==============================================================================================
# Function: test_3d_flight_routes_are_hidden_without_selected_flight
# Description: Verifies 3d flight routes are hidden without selected flight.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_flight_routes_are_hidden_without_selected_flight():
    from src.gui.gui_3d import SectorMap3DView, _ViewState
    state = _ViewState(selected=None, entries=[object()])
    view = NS(state=state, flights_input=NS(isChecked=lambda: True),
              path_item=Mock(), inside_item=Mock(), marker_item=Mock())
    SectorMap3DView.update_flights(view)
    assert view.flight_count == 0
    assert view.section_paths == [] and view.section_markers == []
    for item in (view.path_item, view.inside_item, view.marker_item):
        item.setVisible.assert_called_once_with(False)

# ==============================================================================================
# Function: test_3d_section_filters_traffic_outside_corridor_without_losing_highlight
# Description: Verifies 3d section filters traffic outside corridor without losing highlight.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_section_filters_traffic_outside_corridor_without_losing_highlight():
    from src.gui.gui_3d import SectorMap3DView, _ViewState
    from src.services.scene_3d import SectionLine
    state = _ViewState(flight_level=350, traffic_time=datetime(2016, 7, 28, 10))
    state.section = SectionLine(0, 0, 100, 0)
    view = NS(state=state, projection=object(), draw_section_line=Mock(),
              section_view=NS(corridor=lambda: 10., set_data=Mock()),
              sector_items={}, section_traffic=(np.array([30., 50.]),
                np.array([2., 30.]), np.array([300., 400.]), np.array([True, False])),
              section_trails=np.zeros((0, 3)), flights_input=NS(isChecked=lambda: False))
    SectorMap3DView.update_section(view)
    result = view.section_view.set_data.call_args.args[0]
    assert result.flight_level == 350 and result.time_text == '10:00'
    assert result.aircraft.shape == (1, 2)
    assert result.aircraft[0, 0] == pytest.approx(30.)
    assert result.aircraft_highlighted.tolist() == [True]
    assert result.sectors == []

# ==============================================================================================
# Function: test_3d_section_is_not_redrawn_if_no_line_selected
# Description: Verifies 3d section is not redrawn if no line selected.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_section_is_not_redrawn_if_no_line_selected():
    from src.gui.gui_3d import SectorMap3DView, _ViewState
    view = NS(state=_ViewState(), projection=object(), draw_section_line=Mock())
    SectorMap3DView.update_section(view)
    view.draw_section_line.assert_not_called()

# ==============================================================================================
# Function: test_3d_status_hint_prompts_a_and_b_then_hides_outside_section_mode
# Description: Verifies 3d status hint prompts a and b then hides outside section mode.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_status_hint_prompts_a_and_b_then_hides_outside_section_mode():
    from src.gui.gui_3d import SectorMap3DView, _ViewState
    state = _ViewState()
    check = {'active': True}
    view = NS(section_button=NS(isChecked=lambda: check['active']),
              state=state, footer_hint=Mock())
    SectorMap3DView.update_status_text(view)
    assert 'point A' in view.footer_hint.setText.call_args.args[0]
    state.section_start = (0., 0.)
    SectorMap3DView.update_status_text(view)
    assert 'point B' in view.footer_hint.setText.call_args.args[0]
    check['active'] = False
    SectorMap3DView.update_status_text(view)
    view.footer_hint.clear.assert_called_once()
    view.footer_hint.hide.assert_called_once()

# ====================================================================================================
# Function: test_3d_ground_intersection_requires_projection_and_uses_raycast
# Description: Verifies 3d ground intersection requires projection and uses raycast.
#
# Inputs:
#   monkeypatch         : Pytest helper for replacing attributes during the test [pytest.MonkeyPatch].
#
# Outputs:
#   return              : Test function completion status [None].
# ====================================================================================================
def test_3d_ground_intersection_requires_projection_and_uses_raycast(monkeypatch):
    from src.gui import gui_3d
    ray = Mock(return_value=(np.array([0., 0., 10.]), np.array([0., 0., -1.])))
    view = NS(projection=None, canvas=NS(ray=ray))
    assert gui_3d.SectorMap3DView.ground_hit(view, 'position') is None
    ray.assert_not_called()
    view.projection = object()
    hit = gui_3d.SectorMap3DView.ground_hit(view, 'position')
    assert hit == pytest.approx((0., 0.))
    ray.assert_called_once_with('position')

# ====================================================================================================
# Function: test_3d_hover_clears_cursor_and_tooltip_if_no_sector
# Description: Verifies 3d hover clears cursor and tooltip if no sector.
#
# Inputs:
#   monkeypatch         : Pytest helper for replacing attributes during the test [pytest.MonkeyPatch].
#
# Outputs:
#   return              : Test function completion status [None].
# ====================================================================================================
def test_3d_hover_clears_cursor_and_tooltip_if_no_sector(monkeypatch):
    from src.gui import gui_3d
    tooltip = Mock()
    monkeypatch.setattr(gui_3d, 'QToolTip', tooltip)
    view = NS(hover_position='position', pick=lambda _: None, canvas=Mock())
    gui_3d.SectorMap3DView.update_hover(view)
    tooltip.hideText.assert_called_once()
    view.canvas.unsetCursor.assert_called_once()

# ==============================================================================================
# Function: test_3d_camera_fit_recalculates_zoom_range_using_visible_bounds
# Description: Verifies 3d camera fit recalculates zoom range using visible bounds.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_camera_fit_recalculates_zoom_range_using_visible_bounds():
    from src.gui.gui_3d import SectorMap3DView
    from src.services.scene_3d import SceneProjection
    canvas = Mock()
    canvas.width.return_value = 800
    canvas.height.return_value = 500
    canvas.opts = {'fov': 60., 'distance': 200.}
    view = NS(fitted_bounds=(0., 0., 200., 100.), scene_bounds=(0., 0., 100., 100.),
              projection=SceneProjection(0., 0.), canvas=canvas, max_level=350.,
              vertical_scale=lambda: 10., reserved_right_px=0, terrain_camera_timer=Mock())
    SectorMap3DView.fit_camera(view, elevation=0., azimuth=270.)
    kwargs = canvas.setCameraPosition.call_args.kwargs
    assert kwargs['elevation'] == 0. and kwargs['azimuth'] == 270.
    assert kwargs['distance'] > 0
    assert kwargs['pos'].x() == pytest.approx(100.)
    assert kwargs['pos'].y() == pytest.approx(50.)
    canvas.set_zoom_reference.assert_called_once_with(200.)
    view.terrain_camera_timer.start.assert_called_once()

# ==============================================================================================
# Function: test_3d_sector_style_updates_gl_colors_only_when_status_changes
# Description: Verifies 3d sector style updates gl colors only when status changes.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_sector_style_updates_gl_colors_only_when_status_changes():
    from src.gui.gui_3d import SectorMap3DView, STATUS_STYLES, VOLUME_DEPTH
    meshdata = Mock()
    mesh_item = Mock()
    mesh_item.opts = {'meshdata': meshdata}
    edge_item = Mock()
    style = STATUS_STYLES['warning']
    geometry = NS(mesh=NS(shade=np.array([0.5, 1.])))
    items = NS(style=None, mesh_item=mesh_item, edge_item=edge_item, geometry=geometry)
    view = NS(sector_items={'CORE': items}, style_for=lambda _: style,
              state=NS(selected='CORE'))
    SectorMap3DView.update_colors(view)
    assert items.style == style
    faces = meshdata.setFaceColors.call_args.args[0]
    assert faces.shape == (2, 4)
    assert faces[0, 3] == pytest.approx(style.fill_alpha)
    assert faces[1, 3] == pytest.approx(style.fill_alpha)
    mesh_item.setDepthValue.assert_called_once_with(VOLUME_DEPTH + 2)
    SectorMap3DView.update_colors(view)
    assert meshdata.setFaceColors.call_count == 1