from __future__ import annotations

from datetime import datetime
from importlib.util import find_spec
from types import SimpleNamespace as NS
from unittest.mock import Mock

import numpy as np
import pytest
from shapely.geometry import box

pytestmark = [
    pytest.mark.gui,
    pytest.mark.skipif(
        any(find_spec(name) is None for name in ("PySide6", "pyqtgraph", "OpenGL")),
        reason="Requires the application's Qt and OpenGL Python bindings",
    ),
]

@pytest.fixture(scope="module")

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
# Class: RecordingItem
# Description: Groups test cases for recordingitem.
# ==============================================================================================
class RecordingItem:
    
    def __init__(self, *args, **kwargs):
        self.options = kwargs
        self.visible = None
        self.depth = None
        self.data = None
        self.opts = {"meshdata": kwargs.get("meshdata", Mock())}
        self.transform_actions = []

    def setDepthValue(self, value):
        self.depth = value

    def setVisible(self, value):
        self.visible = value

    def setData(self, *args, **kwargs):
        self.data = {"data": args[0], **kwargs} if args else kwargs

    def setMeshData(self, **kwargs):
        self.data = kwargs

    def resetTransform(self):
        self.transform_actions.append("reset")

    def scale(self, *args):
        self.transform_actions.append(("scale", args))

    def translate(self, *args):
        self.transform_actions.append(("translate", args))

# ====================================================================================================
# Function: _fake_gl
# Description: Provides a test helper for fake gl.
#
# Inputs:
#   monkeypatch         : Pytest helper for replacing attributes during the test [pytest.MonkeyPatch].
#   module              : Module used by the test [Module].
#
# Outputs:
#   return              : Value produced by the helper [None].
# ====================================================================================================
def _fake_gl(monkeypatch, module):
    gl = NS(
        MeshData=lambda **kwargs: NS(**kwargs),
        GLMeshItem=RecordingItem,
        GLImageItem=RecordingItem,
        GLLinePlotItem=RecordingItem,
        GLScatterPlotItem=RecordingItem,
    )
    monkeypatch.setattr(module, "gl", gl, raising=False)
    return gl

# ====================================================================================================
# Function: test_build_scene_registers_complete_layer_stack_without_native_gl
# Description: Verifies build scene registers complete layer stack without native gl.
#
# Inputs:
#   monkeypatch         : Pytest helper for replacing attributes during the test [pytest.MonkeyPatch].
#
# Outputs:
#   return              : Test function completion status [None].
# ====================================================================================================
def test_build_scene_registers_complete_layer_stack_without_native_gl(monkeypatch):
    import src.gui.gui_3d as module

    _fake_gl(monkeypatch, module)
    monkeypatch.setattr(module, "_LabelLayer", RecordingItem, raising=False)
    canvas = NS(addItem=Mock())
    view = NS(canvas=canvas)
    module.SectorMap3DView.build_scene(view)

    layer_names = (
        "ground_item", "terrain_wide_item", "terrain_item", "graticule_item",
        "footprint_item", "level_plane_item", "level_cut_item", "traffic_item",
        "trail_item", "path_item", "inside_item", "marker_item",
        "section_line_item", "section_curtain_item", "label_layer",
    )
    items = [getattr(view, name) for name in layer_names]
    assert canvas.addItem.call_count == len(layer_names)
    assert [call.args[0] for call in canvas.addItem.call_args_list] == items
    assert all(item.depth is not None for item in items[:-1])
    assert all(item.visible is False for item in items[:-1])
    assert view.label_layer.visible is True
    assert view.terrain_item.depth > view.terrain_wide_item.depth > view.ground_item.depth
    assert view.marker_item.depth > view.traffic_item.depth
    assert {id(item) for item in view.scaled_items} == {
        id(getattr(view, name)) for name in (
            "level_plane_item", "level_cut_item", "traffic_item", "trail_item",
            "path_item", "inside_item", "marker_item", "section_line_item",
            "section_curtain_item", "label_layer",
        )
    }

# ====================================================================================================
# Function: test_3d_constructor_sets_initial_state_without_creating_a_gpu_surface
# Description: Verifies 3d constructor sets initial state without creating a gpu surface.
#
# Inputs:
#   qapp                : Qapp used by the test [QApplication].
#   monkeypatch         : Pytest helper for replacing attributes during the test [pytest.MonkeyPatch].
#
# Outputs:
#   return              : Test function completion status [None].
# ====================================================================================================
def test_3d_constructor_sets_initial_state_without_creating_a_gpu_surface(qapp, monkeypatch):
    import src.gui.gui_3d as module

    canvas = Mock()
    canvas.camera_changed = NS(connect=Mock())

    def make_canvas(self):
        self.canvas = canvas
        self.section_window = None

    def make_scene(self):
        self.terrain_wide_item = RecordingItem()
        self.terrain_item = RecordingItem()
    tiles = []

    def make_tiles(*args):
        obj = NS(changed=NS(connect=Mock()), shutdown=Mock())
        tiles.append(obj)
        return obj

    monkeypatch.setattr(module.SectorMap3DView, "build_ui", make_canvas)
    monkeypatch.setattr(module.SectorMap3DView, "build_scene", make_scene)
    monkeypatch.setattr(module, "_TerrainTiles", make_tiles)

    widget = module.SectorMap3DView()
    try:
        assert widget.state.selected is None and widget.state.entries == []
        assert widget.geometry_cache == {} and widget.section_cache == {}
        assert widget.section_traffic is None and len(widget.section_trails) == 0
        assert widget.fitted_bounds is None and widget.animation is None
        assert len(tiles) == 2
        assert canvas.camera_changed.connect.call_count == 1
        assert all(t.changed.connect.call_count == 1 for t in tiles)
        canvas.isValid.return_value = False
        widget.shutdown()
        assert widget._is_shutting_down is True
        assert all(t.shutdown.call_count == 1 for t in tiles)
        widget.shutdown()
        assert all(t.shutdown.call_count == 1 for t in tiles)
    finally:
        widget.deleteLater()
        qapp.processEvents()

# ====================================================================================================
# Function: test_updating_3d_sectors_creates_only_changed_items_and_keeps_camera_fit
# Description: Verifies updating 3d sectors creates only changed items and keeps camera fit.
#
# Inputs:
#   monkeypatch         : Pytest helper for replacing attributes during the test [pytest.MonkeyPatch].
#
# Outputs:
#   return              : Test function completion status [None].
# ====================================================================================================
def test_updating_3d_sectors_creates_only_changed_items_and_keeps_camera_fit(monkeypatch):
    import src.gui.gui_3d as module

    _fake_gl(monkeypatch, module)

    def make_geometry(name, bounds):
        return NS(
            bounds=bounds, display_top_level=400,
            mesh=NS(vertices=np.zeros((3, 3)), faces=np.array([[0, 1, 2]]),
                    edges=np.zeros((2, 3)), shade=np.ones(1)),
        )

    primary = NS(name="CORE")
    context = NS(name="NEAR")
    geometries = {"CORE": make_geometry("CORE", (0, 0, 100, 100)),
                  "NEAR": make_geometry("NEAR", (100, 0, 150, 100))}
    view = NS(
        state=NS(primary=[primary], context=[context]),
        projection=object(), ensure_projection=Mock(),
        displayed_sectors=lambda: [primary, context],
        sector_geometry=lambda sector: geometries[sector.name],
        sector_items={}, fitted_bounds=None, scene_bounds=None, max_level=0,
        canvas=Mock(), scale_item=Mock(), fit_camera=Mock(),
    )
    method = module.SectorMap3DView.update_sectors
    method(view)
    assert set(view.sector_items) == {"CORE", "NEAR"}
    assert view.scene_bounds == pytest.approx((0, 0, 150, 100))
    assert view.fitted_bounds == pytest.approx((0, 0, 100, 100))
    assert view.canvas.addItem.call_count == 4
    view.fit_camera.assert_called_once_with(elevation=35.0)

    method(view)
    assert view.canvas.addItem.call_count == 4
    assert view.fit_camera.call_count == 1

    geometries.pop("NEAR")
    view.displayed_sectors = lambda: [primary]
    method(view)
    assert set(view.sector_items) == {"CORE"}
    assert view.canvas.removeItem.call_count == 2
    assert view.fit_camera.call_count == 1

# ================================================================================================
# Function: test_updating_3d_sector_colors_changes_mesh_and_outline_when_selection_changes
# Description: Verifies updating 3d sector colors changes mesh and outline when selection changes.
#
# Outputs:
#   return              : Test function completion status [None].
# ================================================================================================
def test_updating_3d_sector_colors_changes_mesh_and_outline_when_selection_changes():
    import src.gui.gui_3d as module

    mesh_data = Mock()
    mesh_item = Mock()
    mesh_item.opts = {"meshdata": mesh_data}
    edge_item = Mock()
    geometry = NS(mesh=NS(shade=np.array([1.0, 0.7], dtype=np.float32)))
    items = NS(geometry=geometry, mesh_item=mesh_item, edge_item=edge_item, style=None)
    state = NS(primary=[NS(name="CORE")], context=[], selected=None, statuses={"CORE": "overloaded"})
    view = NS(state=state, sector_items={"CORE": items})
    view.style_for = lambda name: module.SectorMap3DView.style_for(view, name)

    module.SectorMap3DView.update_colors(view)
    unselected_color = mesh_data.setFaceColors.call_args.args[0].copy()
    assert unselected_color.shape == (2, 4)
    assert mesh_data.setFaceColors.call_count == 1
    assert edge_item.setData.call_count == 1

    module.SectorMap3DView.update_colors(view)
    assert mesh_data.setFaceColors.call_count == 1  # cached style
    state.selected = "CORE"
    module.SectorMap3DView.update_colors(view)
    selected_color = mesh_data.setFaceColors.call_args.args[0]
    assert mesh_data.setFaceColors.call_count == 2
    assert not np.array_equal(selected_color, unselected_color)
    assert mesh_item.setDepthValue.call_count == 2

# ==============================================================================================
# Function: test_3d_terrain_refresh_follows_visible_ground_samples_and_clips_bounds
# Description: Verifies 3d terrain refresh follows visible ground samples and clips bounds.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_terrain_refresh_follows_visible_ground_samples_and_clips_bounds():
    import src.gui.gui_3d as module
    from src.services.scene_3d import SceneProjection

    projection = SceneProjection(0, 0)

    def ray(point):
        return np.array([point.x() / 10, point.y() / 10, 100.]), np.array([0., 0., -1.])
    terrain = NS(request=Mock())
    view = NS(
        projection=projection, terrain_input=NS(isChecked=lambda: True),
        wide_ground_rectangle=lambda: (0., 0., 100., 100.),
        canvas=NS(width=lambda: 800, height=lambda: 600, ray=ray),
        terrain=terrain,
    )
    module.SectorMap3DView.refresh_visible_terrain(view)
    terrain.request.assert_called_once()
    left, top, right, bottom = terrain.request.call_args.args
    assert all(np.isfinite([left, top, right, bottom]))
    assert left < right and top < bottom

    view.terrain_input = NS(isChecked=lambda: False)
    module.SectorMap3DView.refresh_visible_terrain(view)
    terrain.request.assert_called_once()

# ==============================================================================================
# Function: test_ground_geometry_refresh_is_cached_until_region_or_layer_changes
# Description: Verifies ground geometry refresh is cached until region or layer changes.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_ground_geometry_refresh_is_cached_until_region_or_layer_changes():
    import src.gui.gui_3d as module
    from src.services.scene_3d import SceneProjection

    view = NS(
        scene_bounds=(0., 0., 100., 100.),
        ground_rectangle=lambda *args: (-10., -10., 110., 110.),
        wide_ground_rectangle=lambda: (-20., -20., 120., 120.),
        projection=SceneProjection(0, 0),
        state=NS(primary=[NS(name="CORE")]),
        terrain_input=NS(isChecked=lambda: False),
        ground_key=None, ground_item=RecordingItem(),
        graticule_item=RecordingItem(), footprint_item=RecordingItem(),
        geometry_cache={"CORE": NS(footprint=box(10, 10, 40, 40))},
        update_terrain_texture=Mock(), refresh_visible_terrain=Mock(),
    )
    module.SectorMap3DView.update_ground(view)
    assert view.ground_item.visible is True
    assert view.graticule_item.visible is True
    assert view.footprint_item.visible is True
    assert len(view.graticule_item.data["pos"]) > 0
    assert len(view.footprint_item.data["pos"]) > 0
    assert view.update_terrain_texture.call_count == 1

    module.SectorMap3DView.update_ground(view)
    assert view.update_terrain_texture.call_count == 1
    view.terrain_input = NS(isChecked=lambda: True)
    view.terrain_wide = NS(request=Mock())
    view.refresh_visible_terrain = Mock()
    module.SectorMap3DView.update_ground(view)
    view.terrain_wide.request.assert_called_once()
    assert view.update_terrain_texture.call_count == 2

# ==============================================================================================
# Function: test_3d_level_plane_reuses_sector_footprint_for_cut_at_selected_fl
# Description: Verifies 3d level plane reuses sector footprint for cut at selected fl.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_level_plane_reuses_sector_footprint_for_cut_at_selected_fl():
    import src.gui.gui_3d as module

    bounds = (0., 0., 100., 80.)
    plane, cut_item = RecordingItem(), RecordingItem()
    view = NS(
        scene_bounds=bounds,
        ground_rectangle=lambda: bounds,
        level_plane_input=NS(isChecked=lambda: True),
        level_plane_item=plane, level_cut_item=cut_item,
        state=NS(flight_level=350, primary=[NS(name="CORE")]),
        projection=NS(z=lambda fl: fl / 10),
        geometry_cache={"CORE": NS(footprint_at=lambda fl: box(10, 10, 40, 40))},
    )
    module.SectorMap3DView.update_level_plane(view)
    assert plane.visible is True and cut_item.visible is True
    assert plane.data["vertexes"].shape == (4, 3)
    assert len(cut_item.data["pos"]) > 8
    assert np.all(cut_item.data["pos"][:, 2] == 35.)
    view.level_plane_input = NS(isChecked=lambda: False)
    module.SectorMap3DView.update_level_plane(view)
    assert plane.visible is False and cut_item.visible is False

# ==============================================================================================
# Function: test_section_profile_receives_only_corridor_aircraft_and_selected_sector
# Description: Verifies section profile receives only corridor aircraft and selected sector.
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_section_profile_receives_only_corridor_aircraft_and_selected_sector():
    import src.gui.gui_3d as module
    from src.services.scene_3d import SectionLine

    line = SectionLine(0., 0., 100., 0.)
    section_view = NS(corridor=lambda: 5., set_data=Mock())
    view = NS(
        state=NS(section=line, primary=[NS(name="CORE")], selected="CORE",
                 overlays_visible=True, flight_level=350,
                 traffic_time=datetime(2016, 7, 28, 10, 30)),
        projection=object(),
        section_view=section_view, draw_section_line=Mock(),
        sector_items={"CORE": NS(geometry=NS(bottom_level=100, top_level=400))},
        style_for=lambda name: NS(fill="#2563eb", fill_alpha=.5, edge="#123456", text="#ffffff"),
        section_sector_rectangles=lambda name, geometry, line: [(10., 40., 100., 400.)],
        section_traffic=(np.array([20., 50.]), np.array([0., 20.]),
                         np.array([350., 450.]), np.array([True, False])),
        section_trails=np.array([[0., 0., 300.], [20., 0., 350.]]),
        section_paths=[(np.array([[10., 0., 300.], [40., 0., 350.]]), False)],
        section_markers=[(np.array([20., 0., 350.]), "#059669")],
        flights_input=NS(isChecked=lambda: True),
    )
    module.SectorMap3DView.update_section(view)
    section_view.set_data.assert_called_once()
    data = section_view.set_data.call_args.args[0]
    assert data.length == pytest.approx(100)
    assert len(data.sectors) == 1 and data.sectors[0].name == "CORE"
    assert data.sectors[0].primary and data.sectors[0].selected
    assert data.aircraft.shape == (1, 2)
    assert data.aircraft[0].tolist() == pytest.approx([20., 350.])
    assert data.aircraft_highlighted.tolist() == [True]
    assert data.time_text == "10:30"
    assert len(data.markers) == 1

# ==============================================================================================
# Function: test_3d_traffic_snapshot_and_entry_path_use_real_synthetic_flights
# Description: Verifies 3d traffic snapshot and entry path use real synthetic flights.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_traffic_snapshot_and_entry_path_use_real_synthetic_flights(synthetic_pipeline):
    import src.gui.gui_3d as module
    from src.services.scene_3d import SceneProjection, TrafficIndex
    from tests.conftest import at

    projection = SceneProjection(0, 0)
    traffic = TrafficIndex(synthetic_pipeline["trajectories"])
    entry = next(e for e in synthetic_pipeline["entries"] if e.flight_identifier == 1)
    item_traffic, item_trails = Mock(), Mock()
    item_path, item_inside, item_markers = Mock(), Mock(), Mock()

    def scene_points(longitude, latitude, levels):
        x, y = projection.xy(longitude, latitude)
        return np.column_stack((x, y, projection.z(levels))).astype(np.float32)

    def section_points(coords):
        x, y = projection.xy(coords[:, 0], coords[:, 1])
        return np.column_stack((x, y, coords[:, 2]))

    view = NS(
        state=NS(traffic_time=at(10, 20), window=None, entries=[entry], selected="CORE"),
        traffic_input=NS(isChecked=lambda: True),
        trails_input=NS(isChecked=lambda: True),
        flights_input=NS(isChecked=lambda: True),
        traffic_index=lambda: traffic, projection=projection,
        wide_ground_rectangle=lambda: (-300., -300., 300., 300.),
        scene_points=scene_points, section_points=section_points,
        traffic_item=item_traffic, trail_item=item_trails,
        path_item=item_path, inside_item=item_inside, marker_item=item_markers,
    )

    module.SectorMap3DView.update_traffic(view)
    assert view.traffic_count >= 1
    assert view.section_traffic is not None
    assert len(view.section_traffic[0]) >= view.traffic_count
    assert any(view.section_traffic[3])
    assert item_traffic.setData.call_count == 1
    assert "pos" in item_traffic.setData.call_args.kwargs

    module.SectorMap3DView.update_flights(view)
    assert view.flight_count == 1
    assert view.section_paths
    assert len(view.section_markers) == 2
    assert item_path.setData.call_count == 1
    assert item_inside.setData.call_count == 1
    assert item_markers.setData.call_count == 1

    view.trails_input = NS(isChecked=lambda: False)
    module.SectorMap3DView.update_traffic(view)
    item_trails.setVisible.assert_called_with(False)
    view.flights_input = NS(isChecked=lambda: False)
    module.SectorMap3DView.update_flights(view)
    assert view.flight_count == 0 and not view.section_markers
    for item in (item_path, item_inside, item_markers):
        item.setVisible.assert_called_with(False)

# ==============================================================================================
# Function: test_terrain_layer_uses_correct_image_orientation_and_version_cache
# Description: Verifies terrain layer uses correct image orientation and version cache.
#
# Inputs:
#   qapp                : Qapp used by the test [QApplication].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_terrain_layer_uses_correct_image_orientation_and_version_cache(qapp):
    from PySide6.QtGui import QImage, QColor
    import src.gui.gui_3d as module
    from src.services.scene_3d import SceneProjection

    image = QImage(3, 2, QImage.Format.Format_RGBA8888)
    image.fill(QColor("#223344"))
    image.setPixelColor(0, 0, QColor("#ff0000"))
    image.setPixelColor(0, 1, QColor("#0000ff"))
    item = RecordingItem()
    tiles = NS(image=image, tiles_drawn=1, version=5,
               mercator_bounds=lambda: (0.49, 0.49, 0.51, 0.51))
    view = NS(
        projection=SceneProjection(0, 0),
        terrain_input=NS(isChecked=lambda: True),
        terrain_versions={},
    )
    module.SectorMap3DView.update_terrain_layer(view, tiles, item)
    assert item.visible is True
    data = item.data["data"]
    assert data.shape == (3, 2, 4)
    assert data[0, 1, 0] == 255
    assert data[0, 0, 2] == 255
    assert view.terrain_versions[id(tiles)] == 5
    first = item.data
    module.SectorMap3DView.update_terrain_layer(view, tiles, item)
    assert item.data is first
    tiles.version = 6
    module.SectorMap3DView.update_terrain_layer(view, tiles, item)
    assert view.terrain_versions[id(tiles)] == 6
    tiles.tiles_drawn = 0
    module.SectorMap3DView.update_terrain_layer(view, tiles, item)
    assert item.visible is False

# ==============================================================================================
# Function: test_3d_controls_build_with_real_qt_signals_but_without_gpu
# Description: Verifies 3d controls build with real qt signals but without gpu.
#
# Inputs:
#   qapp                : Qapp used by the test [QApplication].
#   monkeypatch         : Pytest helper for replacing attributes during the test [pytest.MonkeyPatch].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_controls_build_with_real_qt_signals_but_without_gpu(qapp, monkeypatch):
    from PySide6.QtCore import QPointF, Signal
    from PySide6.QtWidgets import QWidget
    import src.gui.gui_3d as module

# ==============================================================================================
# Class: DummyCanvas
# Description: Groups test cases for dummycanvas.
#
# Attributes:
#   clicked             : Clicked value used by the tests [Signal].
#   hovered             : Hovered value used by the tests [Signal].
#   left                : Left value used by the tests [Signal].
#   camera_changed      : Camera changed value used by the tests [Signal].
# ==============================================================================================
    class DummyCanvas(QWidget):
        clicked = Signal(QPointF)
        hovered = Signal(QPointF)
        left = Signal()
        camera_changed = Signal()

        def isValid(self):
            return False

# ==============================================================================================
# Class: DummyTiles
# Description: Groups test cases for dummytiles.
# ==============================================================================================
    class DummyTiles:

        def __init__(self, *args):
            self.changed = NS(connect=Mock())
            self.shutdown = Mock()

# ==============================================================================================
# Function: scene_without_gpu
# Description: Provides a test helper for scene without gpu.
#
# Inputs:
#   widget              : Widget used by the test [QWidget].
#
# Outputs:
#   return              : Value produced by the helper [None].
# ==============================================================================================
    def scene_without_gpu(widget):
        widget.terrain_wide_item = RecordingItem()
        widget.terrain_item = RecordingItem()
        widget.section_line_item = RecordingItem()
        widget.section_curtain_item = RecordingItem()

    monkeypatch.setattr(module, "_SceneCanvas", DummyCanvas)
    monkeypatch.setattr(module, "_TerrainTiles", DummyTiles)
    monkeypatch.setattr(module.SectorMap3DView, "build_scene", scene_without_gpu)
    widget = module.SectorMap3DView()
    try:
        assert widget.canvas.parent() is not None
        assert widget.options_panel.objectName() == "viewOptionsPanel"
        assert widget.all_levels_input.isChecked()
        assert widget.traffic_input.isChecked()
        assert widget.flights_input.isChecked()
        assert widget.terrain_input.isChecked()
        assert widget.section_view.isHidden()
        assert widget.vertical_scale_input.minimum() == 1
        assert widget.vertical_scale_input.maximum() == 60
        assert widget.top_view_button.text() == "Top"
        assert widget.side_view_button.text() == "Side"
        assert widget.section_button.isCheckable()
        assert widget.splitter.count() == 2
        assert widget.section_window is None
    finally:
        widget.shutdown()
        widget.close()
        widget.deleteLater()
        qapp.processEvents()