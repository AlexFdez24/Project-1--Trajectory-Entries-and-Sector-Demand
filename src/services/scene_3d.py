from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from math import cos, pi, radians
from typing import Iterable

import numpy as np
import shapely
from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry
from shapely.geometry.polygon import orient

from src.models.trajectory import Trajectory

# =============================================================================================
# Module: scene_3d
# Description: Geometry used by the 3D sector view. It has no Qt/OpenGL dependency so that it
#              can be tested on its own:
#                - projection of ARE/SO6 coordinates (minutes of arc) and flight levels into
#                  scene units (nautical miles)
#                - triangulated prisms for the sector volumes
#                - ray picking of sector volumes
#                - interpolation of the SO6 trajectories at any time
# =============================================================================================

FEET_PER_NAUTICAL_MILE = 6076.12
NAUTICAL_MILES_PER_TURN = 360.0 * 60.0
MAX_MERCATOR_LATITUDE = 85.0511

LIGHT_DIRECTION = np.array([-0.6, 0.8])
TOP_SHADE = 1.0
BOTTOM_SHADE = 0.62
WALL_SHADE_MIN = 0.66
WALL_SHADE_RANGE = 0.26

# =================================================================================================
# Function: mercator
# Description: Normalised Web Mercator coordinates, the same projection as the map tiles.
#
# Inputs:
#   longitude_degrees : Longitude(s) in degrees [float | np.ndarray].
#   latitude_degrees  : Latitude(s) in degrees [float | np.ndarray].
#
# Outputs:
#   tuple             : (mx, my) in [0, 1], my growing southwards [tuple[np.ndarray, np.ndarray]].
# =================================================================================================
def mercator(longitude_degrees, latitude_degrees) -> tuple[np.ndarray, np.ndarray]:
    longitude = np.asarray(longitude_degrees, dtype=np.float64)
    latitude = np.radians(
        np.clip(np.asarray(latitude_degrees, dtype=np.float64),
                -MAX_MERCATOR_LATITUDE, MAX_MERCATOR_LATITUDE)
    )
    mx = (longitude + 180.0) / 360.0
    my = (1.0 - np.log(np.tan(latitude) + 1.0 / np.cos(latitude)) / pi) / 2.0
    return mx, my

# ========================================================================================================
# Class: SceneProjection
# Description: Web Mercator centred on a reference point and scaled so that one scene unit is one
#              nautical mile at the reference latitude. Mercator keeps the scene aligned with the
#              map tiles (the 2D map uses the same projection) and the NM scale lets the flight
#              levels share the horizontal unit.
#
# Attributes:
#   reference_latitude : Reference latitude in degrees [float].
#   scale              : Nautical miles per normalised Mercator unit [float].
#
# Methods:
#   xy                 : Projects ARE/SO6 coordinates (minutes of arc) [tuple[np.ndarray, np.ndarray]].
#   from_mercator      : Normalised Mercator -> scene coordinates [tuple[np.ndarray, np.ndarray]].
#   to_mercator        : Scene coordinates -> normalised Mercator [tuple[np.ndarray, np.ndarray]].
#   z                  : Flight level -> height in nautical miles [np.ndarray].
#   project_geometry   : Projects a Shapely geometry given in minutes of arc [BaseGeometry].
#
# Attributes:
#   reference_latitude : Latitude used as the origin of the map projection.
#   _mx0               : Projected x-coordinate of the reference point.
#   _my0               : Projected y-coordinate of the reference point.
#   scale              : Scale factor converting projected coordinates to nautical miles.
# ========================================================================================================
class SceneProjection:
    def __init__(self, reference_longitude: float, reference_latitude: float) -> None:
        self.reference_latitude = reference_latitude / 60.0
        mx, my = mercator(reference_longitude / 60.0, self.reference_latitude)
        self._mx0 = float(mx)
        self._my0 = float(my)
        self.scale = NAUTICAL_MILES_PER_TURN * cos(radians(self.reference_latitude))

    def xy(self, longitude, latitude) -> tuple[np.ndarray, np.ndarray]:
        mx, my = mercator(np.asarray(longitude) / 60.0, np.asarray(latitude) / 60.0)
        return self.from_mercator(mx, my)

    def from_mercator(self, mx, my) -> tuple[np.ndarray, np.ndarray]:
        x = (np.asarray(mx) - self._mx0) * self.scale
        y = (self._my0 - np.asarray(my)) * self.scale
        return x, y

    def to_mercator(self, x, y) -> tuple[np.ndarray, np.ndarray]:
        mx = np.asarray(x) / self.scale + self._mx0
        my = self._my0 - np.asarray(y) / self.scale
        return mx, my

    @staticmethod
    def z(flight_level) -> np.ndarray:
        return np.asarray(flight_level, dtype=np.float64) * 100.0 / FEET_PER_NAUTICAL_MILE

    def project_geometry(self, geometry: BaseGeometry) -> BaseGeometry:
        def transform(coordinates: np.ndarray) -> np.ndarray:
            x, y = self.xy(coordinates[:, 0], coordinates[:, 1])
            return np.column_stack((x, y))

        return shapely.transform(geometry, transform)

# ==============================================================================
# Function: polygon_parts
# Description: Flattens a (multi)polygon or collection into its polygon parts.
#
# Inputs:
#   geometry : Any Shapely geometry [BaseGeometry | None].
#
# Outputs:
#   list     : Non-empty polygons [list[Polygon]].
# ==============================================================================
def polygon_parts(geometry: BaseGeometry | None) -> list[Polygon]:
    if geometry is None or geometry.is_empty:
        return []
    if geometry.geom_type == "Polygon":
        return [geometry]
    parts: list[Polygon] = []
    for part in getattr(geometry, "geoms", []):
        parts.extend(polygon_parts(part))
    return parts

# ===============================================================================================
# Class: PrismMesh
# Description: Triangle mesh of one or more extruded polygons, ready to be drawn.
#
# Attributes:
#   vertices : Vertex positions [np.ndarray (n, 3) float32].
#   faces    : Vertex indexes of each triangle [np.ndarray (m, 3) uint32].
#   shade    : Brightness factor of each triangle, 1 = fully lit [np.ndarray (m,) float32].
#   edges    : Outline as consecutive pairs of points (GL "lines") [np.ndarray (k, 3) float32].
# ==============================================================================================
@dataclass
class PrismMesh:
    vertices: np.ndarray
    faces: np.ndarray
    shade: np.ndarray
    edges: np.ndarray

    @staticmethod
    def empty() -> "PrismMesh":
        return PrismMesh(
            vertices=np.zeros((0, 3), dtype=np.float32),
            faces=np.zeros((0, 3), dtype=np.uint32),
            shade=np.zeros(0, dtype=np.float32),
            edges=np.zeros((0, 3), dtype=np.float32),
        )

    @staticmethod
    def concatenate(meshes: Iterable["PrismMesh"]) -> "PrismMesh":
        meshes = [mesh for mesh in meshes if len(mesh.vertices)]
        if not meshes:
            return PrismMesh.empty()
        offsets = np.cumsum([0] + [len(mesh.vertices) for mesh in meshes[:-1]])
        return PrismMesh(
            vertices=np.concatenate([mesh.vertices for mesh in meshes]),
            faces=np.concatenate(
                [mesh.faces + np.uint32(offset) for mesh, offset in zip(meshes, offsets)]
            ),
            shade=np.concatenate([mesh.shade for mesh in meshes]),
            edges=np.concatenate([mesh.edges for mesh in meshes]),
        )

# ==============================================================
# Function: _triangulate
# Description: Triangles covering a polygon (holes respected).
#
# Inputs:
#   polygon : Polygon
#
# Outputs:
#   return : np.ndarray
# ==============================================================
def _triangulate(polygon: Polygon) -> np.ndarray:
    if hasattr(shapely, "constrained_delaunay_triangles"):
        return shapely.get_parts(shapely.constrained_delaunay_triangles(polygon))
    triangles = shapely.get_parts(shapely.delaunay_triangles(polygon))
    return triangles[shapely.within(shapely.centroid(triangles), polygon)]

# ===================================================================================================
# Function: _ring_corners
# Description: Indexes of the ring vertices where the outline turns more than corner_angle degrees.
#
# Inputs:
#   ring : np.ndarray
#   corner_angle : float
#
# Outputs:
#   return : np.ndarray
# ===================================================================================================
def _ring_corners(ring: np.ndarray, corner_angle: float) -> np.ndarray:
    incoming = ring - np.roll(ring, 1, axis=0)
    outgoing = np.roll(ring, -1, axis=0) - ring
    lengths = np.linalg.norm(incoming, axis=1) * np.linalg.norm(outgoing, axis=1)
    cosine = np.einsum("ij,ij->i", incoming, outgoing) / np.maximum(lengths, 1e-12)
    return np.nonzero(cosine < np.cos(np.radians(corner_angle)))[0]

# =======================================================================================
# Function: _segment_pairs
# Description: Turn a polyline into consecutive (start, end) pairs for GL "lines" mode.
#
# Inputs:
#   points : np.ndarray
#   closed : bool
#
# Outputs:
#   return : np.ndarray
# =======================================================================================
def _segment_pairs(points: np.ndarray, closed: bool) -> np.ndarray:
    ends = np.roll(points, -1, axis=0) if closed else points[1:]
    starts = points if closed else points[:-1]
    pairs = np.empty((2 * len(starts), points.shape[1]), dtype=np.float32)
    pairs[0::2] = starts
    pairs[1::2] = ends
    return pairs

# ====================================================================================================
# Function: prism_mesh
# Description: Extrudes a polygon (scene coordinates) between two heights: constrained Delaunay
#              triangles for the top and bottom faces, two triangles per outline edge for the walls.
#              Each face gets a brightness so the volume reads as a solid without GL lighting.
#
# Inputs:
#   footprint    : Horizontal shape in scene coordinates [BaseGeometry].
#   z_bottom     : Height of the lower face [float].
#   z_top        : Height of the upper face [float].
#   corner_angle : Minimum turn (degrees) for a vertex to get a vertical edge line [float].
#
# Outputs:
#   PrismMesh    : Triangles, per-face shade and outline [PrismMesh].
# ====================================================================================================
def prism_mesh(
    footprint: BaseGeometry,
    z_bottom: float,
    z_top: float,
    corner_angle: float = 30.0,
) -> PrismMesh:
    meshes = []
    for part in polygon_parts(footprint):
        part = orient(part, sign=1.0)
        triangles = _triangulate(part)
        if len(triangles) == 0:
            continue
        cap = shapely.get_coordinates(triangles).reshape(-1, 4, 2)[:, :3, :].reshape(-1, 2)
        cap_count = len(cap)

        vertices = [
            np.column_stack((cap, np.full(cap_count, z_top))),
            np.column_stack((cap, np.full(cap_count, z_bottom))),
        ]
        faces = [
            np.arange(cap_count).reshape(-1, 3),
            np.arange(cap_count, 2 * cap_count).reshape(-1, 3),
        ]
        shade = [
            np.full(cap_count // 3, TOP_SHADE),
            np.full(cap_count // 3, BOTTOM_SHADE),
        ]
        edges = []
        offset = 2 * cap_count

        for ring in [part.exterior, *part.interiors]:
            points = np.asarray(ring.coords)[:-1, :2]
            if len(points) < 3:
                continue
            following = np.roll(points, -1, axis=0)
            count = len(points)
            quad = np.empty((count, 4, 3))
            quad[:, 0, :2], quad[:, 0, 2] = points, z_bottom
            quad[:, 1, :2], quad[:, 1, 2] = following, z_bottom
            quad[:, 2, :2], quad[:, 2, 2] = following, z_top
            quad[:, 3, :2], quad[:, 3, 2] = points, z_top
            vertices.append(quad.reshape(-1, 3))

            base = offset + 4 * np.arange(count)
            faces.append(np.column_stack((base, base + 1, base + 2)))
            faces.append(np.column_stack((base, base + 2, base + 3)))
            offset += 4 * count

            direction = following - points
            normals = np.column_stack((direction[:, 1], -direction[:, 0]))
            normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
            lit = np.clip(normals @ (LIGHT_DIRECTION / np.linalg.norm(LIGHT_DIRECTION)), 0.0, 1.0)
            wall_shade = WALL_SHADE_MIN + WALL_SHADE_RANGE * lit
            shade.extend([wall_shade, wall_shade])

            top = np.column_stack((points, np.full(count, z_top)))
            bottom = np.column_stack((points, np.full(count, z_bottom)))
            edges.append(_segment_pairs(top, closed=True))
            edges.append(_segment_pairs(bottom, closed=True))
            corners = _ring_corners(points, corner_angle)
            if len(corners):
                vertical = np.empty((2 * len(corners), 3))
                vertical[0::2] = bottom[corners]
                vertical[1::2] = top[corners]
                edges.append(vertical)

        meshes.append(
            PrismMesh(
                vertices=np.concatenate(vertices).astype(np.float32),
                faces=np.concatenate(faces).astype(np.uint32),
                shade=np.concatenate(shade).astype(np.float32),
                edges=(np.concatenate(edges) if edges else np.zeros((0, 3))).astype(np.float32),
            )
        )
    return PrismMesh.concatenate(meshes)

# ==============================================================================================
# Class: SectorLayer
# Description: Horizontal slice of a sector between two flight levels with a single footprint.
#
# Attributes:
#   footprint    : Horizontal shape in scene coordinates [BaseGeometry].
#   bottom_level : Lower flight level [float].
#   top_level    : Upper flight level [float].
# ==============================================================================================
@dataclass
class SectorLayer:
    footprint: BaseGeometry
    bottom_level: float
    top_level: float

    def contains_level(self, flight_level: float) -> bool:
        return self.bottom_level <= flight_level < self.top_level

# =========================================================================================
# Function: _clean
# Description: Close the hairline gaps left between neighbouring airblocks after a union.
#
# Inputs:
#   footprint : BaseGeometry
#   tolerance : float
#
# Outputs:
#   return : BaseGeometry
# =========================================================================================
def _clean(footprint: BaseGeometry, tolerance: float) -> BaseGeometry:
    if tolerance <= 0 or footprint.is_empty:
        return footprint
    return footprint.buffer(tolerance, join_style="mitre").buffer(-tolerance, join_style="mitre")

# =================================================================================================
# Function: stack_layers
# Description: Merges the volumes of one sector into a stack of layers, so the sector is drawn as
#              one solid instead of one prism per airblock (no inner walls hiding the traffic).
#              Between two consecutive level breakpoints the footprints of all the volumes that
#              cover the band are merged; consecutive bands with the same footprint are joined.
#
# Inputs:
#   volumes   : (footprint in scene coordinates, bottom FL, top FL) of each volume [list[tuple]].
#   tolerance : Gap width (scene units) closed between neighbouring footprints [float].
#
# Outputs:
#   list      : Layers from bottom to top [list[SectorLayer]].
# =================================================================================================
def stack_layers(
    volumes: list[tuple[BaseGeometry, float, float]],
    tolerance: float = 0.05,
) -> list[SectorLayer]:
    volumes = [
        (footprint, bottom, top)
        for footprint, bottom, top in volumes
        if top > bottom and not footprint.is_empty
    ]
    levels = sorted({bottom for _, bottom, _ in volumes} | {top for _, _, top in volumes})
    layers: list[SectorLayer] = []
    for low, high in zip(levels, levels[1:]):
        parts = [footprint for footprint, bottom, top in volumes if bottom <= low and top >= high]
        if not parts:
            continue
        footprint = _clean(shapely.unary_union(parts), tolerance)
        previous = layers[-1] if layers else None
        if (
            previous is not None
            and previous.top_level == low
            and previous.footprint.symmetric_difference(footprint).area
            <= 1e-6 * max(footprint.area, 1.0)
        ):
            previous.top_level = high
            continue
        layers.append(SectorLayer(footprint, low, high))
    return layers

# ===========================================================================
# Function: outline_pairs
# Description: Outline of a polygon at a fixed height, as GL "lines" pairs.
#
# Inputs:
#   footprint : Horizontal shape in scene coordinates [BaseGeometry].
#   z         : Height of the outline [float].
#
# Outputs:
#   np.ndarray: Consecutive (start, end) pairs [np.ndarray (k, 3) float32].
# ===========================================================================
def outline_pairs(footprint: BaseGeometry, z: float) -> np.ndarray:
    pairs = []
    for part in polygon_parts(footprint):
        for ring in [part.exterior, *part.interiors]:
            points = np.asarray(ring.coords)[:-1, :2]
            if len(points) >= 2:
                pairs.append(
                    _segment_pairs(np.column_stack((points, np.full(len(points), z))), closed=True)
                )
    if not pairs:
        return np.zeros((0, 3), dtype=np.float32)
    return np.concatenate(pairs).astype(np.float32)

# ========================================================================================
# Class: PickVolume
# Description: One sector volume in scene coordinates, used to find what the mouse hits.
#
# Attributes:
#   sector_name : Name of the sector the volume belongs to [str].
#   footprint   : Horizontal shape in scene coordinates [BaseGeometry].
#   z_bottom    : Lower height [float].
#   z_top       : Upper height [float].
# ========================================================================================
@dataclass
class PickVolume:
    sector_name: str
    footprint: BaseGeometry
    z_bottom: float
    z_top: float

# ======================================================================================================
# Function: pick_volume
# Description: First volume hit by a ray. For each volume the ray is clipped to the volume's height
#              slab; the horizontal projection of that piece is intersected with the footprint and
#              the closest intersection gives the distance along the ray.
#
# Inputs:
#   origin    : Ray origin [np.ndarray (3,)].
#   direction : Ray direction, not necessarily normalised [np.ndarray (3,)].
#   volumes   : Candidate volumes [list[PickVolume]].
#
# Outputs:
#   tuple     : (volume, ray parameter) of the nearest hit, or None [tuple[PickVolume, float] | None].
# ======================================================================================================
def pick_volume(
    origin: np.ndarray,
    direction: np.ndarray,
    volumes: list[PickVolume],
) -> tuple[PickVolume, float] | None:
    if not volumes:
        return None
    origin = np.asarray(origin, dtype=np.float64)
    direction = np.asarray(direction, dtype=np.float64)
    bottoms = np.array([volume.z_bottom for volume in volumes])
    tops = np.array([volume.z_top for volume in volumes])

    far = 1e9
    if abs(direction[2]) < 1e-12:
        inside = (bottoms <= origin[2]) & (origin[2] <= tops)
        t_enter = np.where(inside, 0.0, np.inf)
        t_exit = np.where(inside, far, -np.inf)
    else:
        t_a = (bottoms - origin[2]) / direction[2]
        t_b = (tops - origin[2]) / direction[2]
        t_enter = np.maximum(np.minimum(t_a, t_b), 0.0)
        t_exit = np.maximum(t_a, t_b)

    candidates = np.nonzero(t_exit >= t_enter)[0]
    if len(candidates) == 0:
        return None

    start = origin[:2] + t_enter[candidates, None] * direction[:2]
    end = origin[:2] + t_exit[candidates, None] * direction[:2]
    degenerate = np.linalg.norm(end - start, axis=1) < 1e-9
    end[degenerate] += 1e-6
    lines = shapely.linestrings(np.stack((start, end), axis=1))
    footprints = np.array([volumes[index].footprint for index in candidates], dtype=object)
    hits = np.nonzero(shapely.intersects(lines, footprints))[0]

    best: tuple[PickVolume, float] | None = None
    for hit in hits:
        index = candidates[hit]
        crossing = shapely.intersection(lines[hit], footprints[hit])
        coordinates = shapely.get_coordinates(crossing)
        if len(coordinates) == 0:
            continue
        span = end[hit] - start[hit]
        length = float(span @ span)
        fraction = np.clip((coordinates - start[hit]) @ span / length, 0.0, 1.0)
        t = t_enter[index] + float(fraction.min()) * (t_exit[index] - t_enter[index])
        if degenerate[hit]:
            t = t_enter[index]
        if best is None or t < best[1]:
            best = (volumes[index], t)
    return best

_REFERENCE_ORDINAL = date(2000, 1, 1).toordinal()

# ==========================================================================================
# Function: to_seconds
# Description: Seconds since 2000-01-01, ignoring time zones like the rest of the project.
#
# Inputs:
#   moment : datetime
#
# Outputs:
#   return : float
# ==========================================================================================
def to_seconds(moment: datetime) -> float:
    return _day_time_seconds(moment.date(), moment.time())


# ========================================================
# Function: _day_time_seconds
# Description: Performs the  day time seconds operation.
#
# Inputs:
#   day : date
#   moment : time
#
# Outputs:
#   return : float
# ========================================================
def _day_time_seconds(day: date, moment: time) -> float:
    return (
        (day.toordinal() - _REFERENCE_ORDINAL) * 86400.0
        + moment.hour * 3600.0
        + moment.minute * 60.0
        + moment.second
        + moment.microsecond / 1e6
    )

# ====================================================================================
# Class: TrafficSnapshot
# Description: Positions of the airborne flights at one moment (minutes of arc, FL).
#
# Attributes:
#   flight_identifiers : Flight identifiers [np.ndarray].
#   longitude          : Longitude coordinate of the aircraft position [np.ndarray].
#   latitude           : Latitude coordinate of the aircraft position [np.ndarray].
#   flight_level       : Flight level of the aircraft position [np.ndarray].
# ====================================================================================
@dataclass
class TrafficSnapshot:
    flight_identifiers: np.ndarray
    longitude: np.ndarray
    latitude: np.ndarray
    flight_level: np.ndarray

    def __len__(self) -> int:
        return len(self.flight_identifiers)

# =========================================================================================================
# Class: TrafficIndex
# Description: Column arrays of every SO6 segment so that aircraft positions can be interpolated
#              at any time with a few vectorised numpy operations.
#
# Attributes:
#   call_signs : Call sign of each flight [dict[int, str]].
#
# Methods:
#   positions_at : Positions of all airborne flights at a moment [TrafficSnapshot].
#   path         : Polyline of one flight between two moments [np.ndarray (n, 3): lon, lat, FL].
#   position     : Position of one flight at a moment [np.ndarray (3,) | None].
#
# Attributes:
#   call_signs : Call sign associated with each flight identifier [dict[int, str]].
#   _slices    : Start and end indexes of each flight in the indexed arrays [dict[int, tuple[int, int]]].
#   _flight    : Flight identifiers for the indexed trajectory segments.
#   _t0        : Start timestamps of the indexed trajectory segments.
#   _t1        : End timestamps of the indexed trajectory segments.
#   _start     : Start positions or offsets used for interpolation.
#   _end       : End positions or offsets used for interpolation.
# =========================================================================================================
class TrafficIndex:
    def __init__(self, trajectories: Iterable[Trajectory]) -> None:
        seconds_cache: dict[tuple[date, time], float] = {}

        def seconds(day: date, moment: time) -> float:
            key = (day, moment)
            value = seconds_cache.get(key)
            if value is None:
                value = _day_time_seconds(day, moment)
                seconds_cache[key] = value
            return value

        flights, t0, t1 = [], [], []
        lon0, lat0, fl0, lon1, lat1, fl1 = [], [], [], [], [], []
        self.call_signs: dict[int, str] = {}
        self._slices: dict[int, tuple[int, int]] = {}

        for trajectory in trajectories:
            first = len(flights)
            for segment in trajectory.segments:
                flights.append(trajectory.flight_identifier)
                t0.append(seconds(segment.date_begin, segment.time_begin))
                t1.append(seconds(segment.date_end, segment.time_end))
                lon0.append(segment.lon_begin)
                lat0.append(segment.lat_begin)
                fl0.append(segment.fl_begin)
                lon1.append(segment.lon_end)
                lat1.append(segment.lat_end)
                fl1.append(segment.fl_end)
            if len(flights) > first:
                self._slices[trajectory.flight_identifier] = (first, len(flights))
                self.call_signs[trajectory.flight_identifier] = trajectory.segments[0].call_sign

        self._flight = np.asarray(flights, dtype=np.int64)
        self._t0 = np.asarray(t0, dtype=np.float64)
        self._t1 = np.asarray(t1, dtype=np.float64)
        self._start = np.column_stack((lon0, lat0, fl0)).astype(np.float64) if flights else np.zeros((0, 3))
        self._end = np.column_stack((lon1, lat1, fl1)).astype(np.float64) if flights else np.zeros((0, 3))

    def __len__(self) -> int:
        return len(self._flight)

    def _interpolate(self, indexes: np.ndarray, moments: np.ndarray) -> np.ndarray:
        duration = self._t1[indexes] - self._t0[indexes]
        fraction = np.where(
            duration > 0,
            (moments - self._t0[indexes]) / np.where(duration > 0, duration, 1.0),
            0.0,
        )
        fraction = np.clip(fraction, 0.0, 1.0)[:, None]
        return self._start[indexes] + fraction * (self._end[indexes] - self._start[indexes])

    def _active_indexes(self, t: float) -> np.ndarray:
        indexes = np.nonzero((self._t0 <= t) & (t < self._t1))[0]
        _, unique = np.unique(self._flight[indexes], return_index=True)
        return indexes[unique]

    def positions_at(self, moment: datetime) -> TrafficSnapshot:
        t = to_seconds(moment)
        indexes = self._active_indexes(t)
        points = self._interpolate(indexes, np.full(len(indexes), t))
        return TrafficSnapshot(
            flight_identifiers=self._flight[indexes],
            longitude=points[:, 0],
            latitude=points[:, 1],
            flight_level=points[:, 2],
        )

    def trails_at(self, moment: datetime, seconds: float) -> np.ndarray:
        t = to_seconds(moment)
        indexes = self._active_indexes(t)
        if len(indexes) == 0 or seconds <= 0:
            return np.zeros((0, 3))
        since = t - seconds
        head = self._interpolate(indexes, np.full(len(indexes), t))
        tail = self._interpolate(indexes, np.maximum(self._t0[indexes], since))
        pairs = [np.stack((tail, head), axis=1).reshape(-1, 3)]

        previous = indexes - 1
        valid = (
            (previous >= 0)
            & (self._t0[indexes] > since)
            & (self._flight[np.maximum(previous, 0)] == self._flight[indexes])
        )
        previous = previous[valid]
        if len(previous):
            start = self._interpolate(previous, np.maximum(self._t0[previous], since))
            end = self._end[previous]
            pairs.append(np.stack((start, end), axis=1).reshape(-1, 3))
        return np.concatenate(pairs)

    def path(self, flight_identifier: int, start: datetime, end: datetime) -> np.ndarray:
        bounds = self._slices.get(flight_identifier)
        if bounds is None or end <= start:
            return np.zeros((0, 3))
        t_start, t_end = to_seconds(start), to_seconds(end)
        first, last = bounds
        segment = np.arange(first, last)
        segment = segment[(self._t1[segment] >= t_start) & (self._t0[segment] <= t_end)]
        if len(segment) == 0:
            return np.zeros((0, 3))
        begin = self._interpolate(segment[:1], np.array([max(t_start, self._t0[segment[0]])]))
        ends = self._interpolate(segment, np.minimum(self._t1[segment], t_end))
        return np.concatenate((begin, ends))

    def position(self, flight_identifier: int, moment: datetime) -> np.ndarray | None:
        bounds = self._slices.get(flight_identifier)
        if bounds is None:
            return None
        t = to_seconds(moment)
        first, last = bounds
        segment = np.arange(first, last)
        covering = segment[(self._t0[segment] <= t) & (t <= self._t1[segment])]
        if len(covering) == 0:
            return None
        return self._interpolate(covering[:1], np.array([t]))[0]

# =======================================================================================
# Function: ground_point
# Description: Intersection of a view ray with the horizontal plane z = height.
#
# Inputs:
#   origin, direction : Ray in scene coordinates [np.ndarray (3,)].
#   height            : Height of the plane [float].
#
# Outputs:
#   tuple | None      : (x, y) of the hit, None when the ray is parallel or points away.
# =======================================================================================
def ground_point(origin: np.ndarray, direction: np.ndarray, height: float = 0.0) -> tuple[float, float] | None:
    dz = float(direction[2])
    if abs(dz) < 1e-12:
        return None
    t = (height - float(origin[2])) / dz
    if t < 0:
        return None
    point = origin + t * direction
    return float(point[0]), float(point[1])

# =============================================================================================
# Class: SectionLine
# Description: The line A->B of a vertical section and the conversions to section coordinates.
#
# Attributes:
#   ax : Ax [float].
#   ay : Ay [float].
#   bx : Bx [float].
#   by : By [float].
# =============================================================================================
@dataclass(frozen=True)
class SectionLine:
    ax: float
    ay: float
    bx: float
    by: float

    @property
    def length(self) -> float:
        return float(np.hypot(self.bx - self.ax, self.by - self.ay))

    def _unit(self) -> tuple[float, float]:
        length = self.length
        if length <= 0:
            return 1.0, 0.0
        return (self.bx - self.ax) / length, (self.by - self.ay) / length

    def project(self, x, y) -> tuple[np.ndarray, np.ndarray]:
        ux, uy = self._unit()
        dx = np.asarray(x, dtype=np.float64) - self.ax
        dy = np.asarray(y, dtype=np.float64) - self.ay
        return dx * ux + dy * uy, ux * dy - uy * dx

    def intervals(self, footprint: BaseGeometry) -> list[tuple[float, float]]:
        if self.length <= 0 or footprint is None or footprint.is_empty:
            return []
        line = shapely.LineString([(self.ax, self.ay), (self.bx, self.by)])
        try:
            hit = footprint.intersection(line)
        except shapely.errors.GEOSException:
            hit = footprint.buffer(0).intersection(line)
        result = []
        for part in getattr(hit, "geoms", [hit]):
            if part.is_empty or part.geom_type not in ("LineString", "LinearRing"):
                continue
            xs, ys = np.asarray(part.coords).T
            d, _ = self.project(xs, ys)
            d0, d1 = float(d.min()), float(d.max())
            if d1 - d0 > 1e-6:
                result.append((max(0.0, d0), min(self.length, d1)))
        result.sort()
        joined: list[tuple[float, float]] = []
        for d0, d1 in result:
            if joined and d0 <= joined[-1][1] + 1e-6:
                joined[-1] = (joined[-1][0], max(joined[-1][1], d1))
            else:
                joined.append((d0, d1))
        return joined

    def clip_pairs(self, pairs: np.ndarray, corridor: float) -> np.ndarray:
        pairs = np.asarray(pairs, dtype=np.float64)
        if len(pairs) < 2 or self.length <= 0:
            return np.zeros((0, 2))
        start, end = pairs[0::2], pairs[1::2]
        d0, o0 = self.project(start[:, 0], start[:, 1])
        d1, o1 = self.project(end[:, 0], end[:, 1])
        dd, do = d1 - d0, o1 - o0
        t_in = np.zeros(len(start))
        t_out = np.ones(len(start))
        keep = np.ones(len(start), dtype=bool)
        for p, q in (
            (-dd, d0), (dd, self.length - d0),
            (-do, o0 + corridor), (do, corridor - o0),
        ):
            parallel = np.abs(p) < 1e-12
            keep &= ~(parallel & (q < 0))
            with np.errstate(divide="ignore", invalid="ignore"):
                r = np.where(parallel, 0.0, q / np.where(parallel, 1.0, p))
            entering = ~parallel & (p < 0)
            leaving = ~parallel & (p > 0)
            t_in = np.where(entering, np.maximum(t_in, r), t_in)
            t_out = np.where(leaving, np.minimum(t_out, r), t_out)
        keep &= t_in <= t_out
        if not keep.any():
            return np.zeros((0, 2))
        fl0, fl1 = start[:, 2], end[:, 2]
        result = np.empty((2 * int(keep.sum()), 2))
        for column, t in ((0, t_in[keep]), (1, t_out[keep])):
            result[column::2, 0] = d0[keep] + t * dd[keep]
            result[column::2, 1] = fl0[keep] + t * (fl1[keep] - fl0[keep])
        return result

# ===============================================================================================
# Function: section_rectangles
# Description: Cut of a sector by a vertical section: one rectangle per part of the line inside
#              each layer of the sector.
#
# Inputs:
#   line   : Section line [SectionLine].
#   layers : (footprint, bottom FL, top FL) of each layer [Iterable[tuple]].
#
# Outputs:
#   list   : (d0, d1, bottom FL, top FL) rectangles [list[tuple[float, float, float, float]]].
# ===============================================================================================
def section_rectangles(line: SectionLine, layers) -> list[tuple[float, float, float, float]]:
    rectangles = []
    for footprint, bottom, top in layers:
        for d0, d1 in line.intervals(footprint):
            rectangles.append((d0, d1, float(bottom), float(top)))
    return rectangles