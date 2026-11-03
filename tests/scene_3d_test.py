from datetime import date, datetime, time

import numpy as np
import pytest
from shapely.geometry import Polygon, box

from src.models.trajectory import Trajectory, TrajectorySegment
from src.services.scene_3d import (
    FEET_PER_NAUTICAL_MILE,
    PickVolume,
    SceneProjection,
    TrafficIndex,
    mercator,
    outline_pairs,
    pick_volume,
    prism_mesh,
    stack_layers,
)

DAY = date(2016, 7, 28)


def segment(flight, sequence, begin, end, start, finish, fl_begin, fl_end) -> TrajectorySegment:
    """start / finish are (lon, lat) in minutes of arc, begin / end are times."""
    return TrajectorySegment(
        segment_identifier=f"S{sequence}",
        origin="LEMD",
        destination="LEBL",
        aircraft_type="A320",
        time_begin=begin,
        time_end=end,
        fl_begin=fl_begin,
        fl_end=fl_end,
        status=0,
        call_sign=f"CS{flight}",
        date_begin=DAY,
        date_end=DAY,
        lat_begin=start[1],
        lon_begin=start[0],
        lat_end=finish[1],
        lon_end=finish[0],
        flight_identifier=flight,
        sequence=sequence,
        segment_length=1.0,
        segment_parity_colour=0,
    )


# ---------------------------------------------------------------------------
# Projection
# ---------------------------------------------------------------------------

def test_projection_reference_is_origin_and_units_are_nautical_miles():
    projection = SceneProjection(-3 * 60, 40 * 60)
    x, y = projection.xy(np.array([-3 * 60, -3 * 60, -2 * 60]), np.array([40 * 60, 41 * 60, 40 * 60]))

    assert x[0] == pytest.approx(0) and y[0] == pytest.approx(0)
    # One degree of latitude is 60 NM; Mercator stretches it by ~1/cos(lat) away from the reference.
    assert y[1] == pytest.approx(60, rel=0.02)
    # One degree of longitude is 60 * cos(40 deg) NM at the reference latitude.
    assert x[2] == pytest.approx(60 * np.cos(np.radians(40)), rel=1e-6)


def test_projection_round_trip_through_mercator():
    projection = SceneProjection(120, 2400)
    mx, my = mercator(np.array([1.5, -4.0]), np.array([38.0, 43.0]))
    x, y = projection.from_mercator(mx, my)
    back_x, back_y = projection.to_mercator(x, y)
    assert np.allclose(back_x, mx) and np.allclose(back_y, my)


def test_flight_level_height():
    assert SceneProjection.z(100) == pytest.approx(10000 / FEET_PER_NAUTICAL_MILE)


# ---------------------------------------------------------------------------
# Meshes
# ---------------------------------------------------------------------------

L_SHAPE = Polygon([(0, 0), (10, 0), (10, 5), (5, 5), (5, 10), (0, 10)])


def triangle_areas(vertices: np.ndarray, faces: np.ndarray) -> np.ndarray:
    a, b, c = (vertices[faces[:, i]] for i in range(3))
    return 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)


def test_prism_caps_cover_concave_polygon_exactly():
    mesh = prism_mesh(L_SHAPE, 1.0, 3.0)
    top = np.all(np.isclose(mesh.vertices[mesh.faces][:, :, 2], 3.0), axis=1)
    bottom = np.all(np.isclose(mesh.vertices[mesh.faces][:, :, 2], 1.0), axis=1)

    areas = triangle_areas(mesh.vertices, mesh.faces)
    assert areas[top].sum() == pytest.approx(L_SHAPE.area)
    assert areas[bottom].sum() == pytest.approx(L_SHAPE.area)
    # Walls: perimeter x height.
    walls = ~(top | bottom)
    assert areas[walls].sum() == pytest.approx(L_SHAPE.length * 2.0)
    assert len(mesh.shade) == len(mesh.faces)
    assert mesh.faces.max() < len(mesh.vertices)


def test_prism_edges_include_outlines_and_corner_verticals():
    mesh = prism_mesh(box(0, 0, 4, 2), 0.0, 1.0)
    # 4 top + 4 bottom + 4 vertical segments, two points each.
    assert mesh.edges.shape == (24, 3)


def test_prism_mesh_with_hole_leaves_hole_empty():
    ring = box(0, 0, 10, 10).difference(box(4, 4, 6, 6))
    mesh = prism_mesh(ring, 0.0, 1.0)
    top = np.all(np.isclose(mesh.vertices[mesh.faces][:, :, 2], 1.0), axis=1)
    assert triangle_areas(mesh.vertices, mesh.faces)[top].sum() == pytest.approx(96.0)


def test_outline_pairs_at_height():
    pairs = outline_pairs(box(0, 0, 1, 1), 5.0)
    assert pairs.shape == (8, 3)
    assert np.all(pairs[:, 2] == 5.0)


# ---------------------------------------------------------------------------
# Layers
# ---------------------------------------------------------------------------

def test_stack_layers_merges_neighbouring_airblocks_and_levels():
    layers = stack_layers(
        [
            (box(0, 0, 10, 10), 0, 300),
            (box(10, 0, 20, 10), 0, 300),   # same band, touching -> one footprint
            (box(0, 10, 10, 20), 200, 300),  # only on top
        ]
    )
    assert [(layer.bottom_level, layer.top_level) for layer in layers] == [(0, 200), (200, 300)]
    assert layers[0].footprint.geom_type == "Polygon"
    assert layers[0].footprint.area == pytest.approx(200)
    assert layers[1].footprint.area == pytest.approx(300)
    assert layers[1].contains_level(250) and not layers[1].contains_level(300)


def test_stack_layers_keeps_vertical_gaps():
    layers = stack_layers([(box(0, 0, 1, 1), 0, 100), (box(0, 0, 1, 1), 200, 300)])
    assert [(layer.bottom_level, layer.top_level) for layer in layers] == [(0, 100), (200, 300)]


# ---------------------------------------------------------------------------
# Picking
# ---------------------------------------------------------------------------

VOLUMES = [
    PickVolume("LOW", box(0, 0, 10, 10), 1.0, 3.0),
    PickVolume("HIGH", box(0, 0, 10, 10), 3.0, 5.0),
    PickVolume("EAST", box(20, 0, 30, 10), 0.0, 9.0),
]


def test_vertical_ray_hits_the_top_volume_first():
    hit = pick_volume(np.array([5.0, 5.0, 100.0]), np.array([0.0, 0.0, -1.0]), VOLUMES)
    assert hit[0].sector_name == "HIGH"
    assert hit[1] == pytest.approx(95.0)


@pytest.mark.parametrize("height, expected", [(2.0, "LOW"), (8.0, "EAST"), (80.0, None)])
def test_horizontal_ray_hits_volume_at_its_height(height, expected):
    hit = pick_volume(np.array([-50.0, 5.0, height]), np.array([1.0, 0.0, 0.0]), VOLUMES)
    assert (hit[0].sector_name if hit else None) == expected


def test_oblique_ray_reports_entry_distance():
    # From (-10, 5, 12) going down-right the ray reaches the west wall (x = 0) at z = 2: LOW, t = 10.
    hit = pick_volume(np.array([-10.0, 5.0, 12.0]), np.array([1.0, 0.0, -1.0]), VOLUMES)
    assert hit[0].sector_name == "LOW"
    assert hit[1] == pytest.approx(10.0)


def test_ray_pointing_away_misses():
    assert pick_volume(np.array([5.0, 5.0, 100.0]), np.array([0.0, 0.0, 1.0]), VOLUMES) is None


# ---------------------------------------------------------------------------
# Traffic
# ---------------------------------------------------------------------------

def make_traffic() -> TrafficIndex:
    flight = Trajectory(
        flight_identifier=7,
        segments=[
            segment(7, 1, time(10, 0), time(10, 10), (0, 0), (60, 0), 100, 200),
            segment(7, 2, time(10, 10), time(10, 20), (60, 0), (60, 60), 200, 200),
        ],
    )
    return TrafficIndex([flight])


def test_positions_are_interpolated_in_time():
    snapshot = make_traffic().positions_at(datetime(2016, 7, 28, 10, 5))
    assert list(snapshot.flight_identifiers) == [7]
    assert snapshot.longitude[0] == pytest.approx(30)
    assert snapshot.latitude[0] == pytest.approx(0)
    assert snapshot.flight_level[0] == pytest.approx(150)


def test_no_position_outside_the_flight():
    traffic = make_traffic()
    assert len(traffic.positions_at(datetime(2016, 7, 28, 9, 0))) == 0
    assert traffic.position(7, datetime(2016, 7, 28, 11, 0)) is None


def test_path_is_clipped_to_the_time_interval():
    path = make_traffic().path(7, datetime(2016, 7, 28, 10, 5), datetime(2016, 7, 28, 10, 15))
    assert path[0] == pytest.approx([30, 0, 150])
    assert path[-1] == pytest.approx([60, 30, 200])
    # The vertex between both segments is kept.
    assert any(np.allclose(point, [60, 0, 200]) for point in path)


def test_unknown_flight_has_no_path():
    traffic = make_traffic()
    assert len(traffic.path(99, datetime(2016, 7, 28, 10), datetime(2016, 7, 28, 11))) == 0
    assert traffic.call_signs == {7: "CS7"}


def test_trail_inside_the_current_segment():
    pairs = make_traffic().trails_at(datetime(2016, 7, 28, 10, 5), seconds=120)
    # One pair: from two minutes ago to the current position.
    assert pairs.shape == (2, 3)
    assert pairs[0] == pytest.approx([18, 0, 130])
    assert pairs[1] == pytest.approx([30, 0, 150])


def test_trail_continues_on_the_previous_segment():
    pairs = make_traffic().trails_at(datetime(2016, 7, 28, 10, 11), seconds=120)
    # Current segment (from its start) plus the end of the previous one, same flight.
    assert pairs.shape == (4, 3)
    assert pairs[0] == pytest.approx([60, 0, 200])
    assert pairs[1] == pytest.approx([60, 6, 200])
    assert pairs[2] == pytest.approx([54, 0, 190])
    assert pairs[3] == pytest.approx([60, 0, 200])


def test_trail_never_joins_two_different_flights():
    other = Trajectory(
        flight_identifier=8,
        segments=[segment(8, 1, time(9, 0), time(10, 0), (0, 0), (10, 10), 300, 300)],
    )
    late = Trajectory(
        flight_identifier=9,
        segments=[segment(9, 1, time(10, 0), time(10, 30), (0, 0), (30, 0), 300, 300)],
    )
    pairs = TrafficIndex([other, late]).trails_at(datetime(2016, 7, 28, 10, 1), seconds=300)
    assert pairs.shape == (2, 3)
    assert pairs[0] == pytest.approx([0, 0, 300])
    assert pairs[1] == pytest.approx([1, 0, 300])


def test_no_trail_without_traffic_or_length():
    traffic = make_traffic()
    assert len(traffic.trails_at(datetime(2016, 7, 28, 9, 0), seconds=60)) == 0
    assert len(traffic.trails_at(datetime(2016, 7, 28, 10, 5), seconds=0)) == 0


# ---------------------------------------------------------------------------
# Vertical section
# ---------------------------------------------------------------------------
from src.services.scene_3d import SectionLine, ground_point, section_rectangles  # noqa: E402


def test_ground_point_of_a_downward_ray():
    assert ground_point(np.array([1.0, 2.0, 10.0]), np.array([1.0, 0.0, -2.0])) == pytest.approx((6.0, 2.0))
    assert ground_point(np.array([0.0, 0.0, 10.0]), np.array([1.0, 0.0, 0.0])) is None
    assert ground_point(np.array([0.0, 0.0, 10.0]), np.array([0.0, 0.0, 1.0])) is None


def test_section_projection_distance_and_offset():
    line = SectionLine(0, 0, 10, 0)
    d, off = line.project([5, 5], [3, -3])
    assert list(d) == pytest.approx([5, 5])
    assert list(off) == pytest.approx([3, -3])
    assert line.length == pytest.approx(10)


def test_section_intervals_through_concave_footprint():
    # U shape: the line y = 5 crosses both arms, not the gap between them.
    shape = Polygon([(0, 0), (10, 0), (10, 10), (7, 10), (7, 3), (3, 3), (3, 10), (0, 10)])
    line = SectionLine(-5, 5, 15, 5)
    assert np.allclose(line.intervals(shape), [(5, 8), (12, 15)])


def test_section_intervals_join_touching_parts():
    line = SectionLine(0, 0.5, 4, 0.5)
    footprint = box(0, 0, 2, 1).union(box(2, 0, 3, 1))
    assert np.allclose(line.intervals(footprint), [(0, 3)])
    assert line.intervals(box(10, 10, 11, 11)) == []


def test_section_rectangles_per_layer():
    line = SectionLine(0, 1, 10, 1)
    rectangles = section_rectangles(line, [(box(2, 0, 4, 2), 100, 200), (box(3, 0, 8, 2), 200, 350)])
    assert np.allclose(rectangles, [(2, 4, 100, 200), (3, 8, 200, 350)])


def test_clip_pairs_keeps_the_part_inside_the_corridor():
    line = SectionLine(0, 0, 100, 0)
    pairs = np.array([
        [10, -20, 100], [10, 20, 300],   # crosses the corridor: clipped to |off| <= 5
        [50, 30, 200], [60, 40, 200],    # outside
        [-10, 0, 300], [20, 0, 300],     # starts before A: clipped at d = 0
    ])
    clipped = line.clip_pairs(pairs, corridor=5)
    assert clipped.shape == (4, 2)
    assert clipped[0] == pytest.approx([10, 175])
    assert clipped[1] == pytest.approx([10, 225])
    assert clipped[2] == pytest.approx([0, 300])
    assert clipped[3] == pytest.approx([20, 300])
