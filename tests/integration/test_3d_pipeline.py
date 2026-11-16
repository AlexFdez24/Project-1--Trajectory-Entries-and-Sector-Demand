import numpy as np
import pytest

from src.services.scene_3d import (
    PickVolume, SceneProjection, SectionLine, TrafficIndex,
    pick_volume, prism_mesh, section_rectangles, stack_layers,
)
from tests.conftest import at

pytestmark = pytest.mark.integration

# ==============================================================================================
# Function: test_linked_sector_volumes_generate_renderable_3d_mesh
# Description: Verifies linked sector volumes generate renderable 3d mesh.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_linked_sector_volumes_generate_renderable_3d_mesh(synthetic_pipeline):
    sector = synthetic_pipeline["airspace"].operational_sector("CORE")
    projection = SceneProjection(5, 5)
    layers = stack_layers([
        (projection.project_geometry(volume.polygon), volume.bottom_level, volume.top_level)
        for volume in sector.volumes
    ])
    assert len(layers) == 1
    layer = layers[0]
    assert (layer.bottom_level, layer.top_level) == (100, 400)
    assert layer.footprint.is_valid and layer.footprint.area > 0
    mesh = prism_mesh(layer.footprint, float(projection.z(100)), float(projection.z(400)))
    assert len(mesh.faces) > 0
    assert mesh.faces.max() < len(mesh.vertices)
    assert np.isfinite(mesh.vertices).all()

# ==============================================================================================
# Function: test_section_of_real_operational_footprint_has_exact_flight_level_bounds
# Description: Verifies section of real operational footprint has exact flight level bounds.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_section_of_real_operational_footprint_has_exact_flight_level_bounds(synthetic_pipeline):
    sector = synthetic_pipeline["airspace"].operational_sector("CORE")
    projection = SceneProjection(5, 5)
    geo = projection.project_geometry(sector.footprint)
    x0, y0, x1, y1 = geo.bounds
    line = SectionLine(x0 - 1, (y0 + y1) / 2, x1 + 1, (y0 + y1) / 2)
    rects = section_rectangles(line, [(geo, 100, 400)])
    assert len(rects) == 1
    d0, d1, low, high = rects[0]
    assert d0 == pytest.approx(1)
    assert d1 == pytest.approx(1 + x1 - x0)
    assert (low, high) == (100, 400)

# ==============================================================================================
# Function: test_rendered_traffic_snapshot_matches_detected_flight_entry
# Description: Verifies rendered traffic snapshot matches detected flight entry.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_rendered_traffic_snapshot_matches_detected_flight_entry(synthetic_pipeline):
    data = synthetic_pipeline
    index = TrafficIndex(data["trajectories"])
    entry = next(e for e in data["entries"] if e.flight_identifier == 1)
    snapshot = index.positions_at(entry.entry_time)
    identifiers = list(snapshot.flight_identifiers)
    assert 1 in identifiers
    offset = identifiers.index(1)
    assert snapshot.longitude[offset] == pytest.approx(0)
    assert snapshot.latitude[offset] == pytest.approx(5)
    assert snapshot.flight_level[offset] == pytest.approx(300)
    assert index.position(1, at(10, 20))[0] == pytest.approx(10)

# ==============================================================================================
# Function: test_3d_picking_discriminates_vertical_sectors_in_same_footprint
# Description: Verifies 3d picking discriminates vertical sectors in same footprint.
#
# Inputs:
#   synthetic_pipeline  : Synthetic data and objects used by the test [dict[str, object]].
#
# Outputs:
#   return              : Test function completion status [None].
# ==============================================================================================
def test_3d_picking_discriminates_vertical_sectors_in_same_footprint(synthetic_pipeline):
    airspace = synthetic_pipeline["airspace"]
    projection = SceneProjection(5, 5)
    volumes = []
    for name in ("CORE", "HIGH"):
        for v in airspace.operational_sector(name).volumes:
            volumes.append(PickVolume(
                name, projection.project_geometry(v.polygon),
                float(projection.z(v.bottom_level)), float(projection.z(v.top_level)),
            ))
    x, y = projection.xy(5, 5)
    point = lambda fl: np.array([float(x), float(y), float(projection.z(fl))])
    direction = np.array([0., 0., -1.])
    assert pick_volume(point(700), direction, volumes)[0].sector_name == "HIGH"
    assert pick_volume(point(350), direction, volumes)[0].sector_name == "CORE"