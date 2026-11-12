from src.gui import styles
from .styles import (
    _Style, STATUS_STYLES, SELECTED_STYLES, CONTEXT_STYLE, UNSELECTED_FADE,
    LEVEL_PLANE_COLOR, FOOTPRINT_COLOR, GRATICULE_COLOR, TRAFFIC_COLOR,
    TRAIL_COLOR, FLIGHT_PATH_COLOR, FLIGHT_INSIDE_COLOR, ENTRY_COLOR, EXIT_COLOR,
    BACKGROUND_COLOR, GROUND_COLOR,
)
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from math import radians, tan

import numpy as np
import pyqtgraph.opengl as gl
from OpenGL import GL
from pyqtgraph.opengl.GLGraphicsItem import GLGraphicsItem
from PySide6.QtCore import QElapsedTimer, QEvent, QObject, QPointF, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QInputDevice,
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QMatrix4x4,
    QPainter,
    QPainterPath,
    QPen,
    QPalette,
    QPolygonF,
    QVector3D,
    QVector4D,
)
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QStyle,
    QStyleFactory,
    QProxyStyle,
    QStyleOptionButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)
from shapely.ops import polylabel, unary_union

from .osm_basemap import (
    OSM_ATTRIBUTION, OSM_ATTRIBUTION_STYLE,
    enable_osm_disk_cache, osm_tile_request,
)

from .section_view import (
    SECTION_COLOR,
    GripSplitter,
    SectionData,
    SectionProfileView,
    SectionSector,
    SectionWindow,
    ElidedLabel,
)
from src.services.scene_3d import (
    PickVolume,
    SectionLine,
    ground_point,
    section_rectangles,
    mercator,
    PrismMesh,
    SceneProjection,
    SectorLayer,
    TrafficIndex,
    outline_pairs,
    pick_volume,
    polygon_parts,
    prism_mesh,
    stack_layers,
)

class OptionsTriangleArrowStyle(QProxyStyle):
    """Draw compact spin-box arrows consistently on Windows and macOS."""

    def drawPrimitive(self, element, option, painter, widget=None):
        up_elements = {
            QStyle.PrimitiveElement.PE_IndicatorSpinUp,
            QStyle.PrimitiveElement.PE_IndicatorArrowUp,
        }
        down_elements = {
            QStyle.PrimitiveElement.PE_IndicatorSpinDown,
            QStyle.PrimitiveElement.PE_IndicatorArrowDown,
        }
        if element not in up_elements and element not in down_elements:
            return super().drawPrimitive(element, option, painter, widget)

        rect = option.rect
        cx, cy = rect.center().x(), rect.center().y()
        half_w, half_h = 3, 2
        if element in up_elements:
            points = QPolygonF([
                QPointF(cx - half_w, cy + half_h),
                QPointF(cx + half_w, cy + half_h),
                QPointF(cx, cy - half_h),
            ])
        else:
            points = QPolygonF([
                QPointF(cx - half_w, cy - half_h),
                QPointF(cx + half_w, cy - half_h),
                QPointF(cx, cy + half_h),
            ])
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#374151"))
        painter.drawPolygon(points)
        painter.restore()


class OptionsNoCaretLineEditStyle(QProxyStyle):
    """Hide the text insertion caret while keeping QLineEdit fully editable."""

    def pixelMetric(self, metric, option=None, widget=None):
        if metric == QStyle.PixelMetric.PM_TextCursorWidth:
            return 0
        return super().pixelMetric(metric, option, widget)


class OptionsNoCaretLineEdit(QLineEdit):
    """Editable line edit that suppresses the caret without painting over text."""

    def paintEvent(self, event) -> None:
        was_read_only = self.isReadOnly()
        if not was_read_only:
            self.setReadOnly(True)
        try:
            super().paintEvent(event)
        finally:
            if not was_read_only:
                self.setReadOnly(False)


class OptionsSpinBox(QSpinBox):
    """3D options selector with the same post-step selection fix as the header."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setLineEdit(OptionsNoCaretLineEdit(self))
        base_style = QStyleFactory.create("Fusion")
        if base_style is not None:
            self.setStyle(OptionsTriangleArrowStyle(base_style))
        editor = self.lineEdit()
        if editor is not None:
            # QProxyStyle takes ownership of its base. Create a fresh
            # style to avoid reparenting QApplication's/widget's live style.
            caret_style = OptionsNoCaretLineEditStyle(editor.style().name())
            caret_style.setParent(editor)
            editor.setStyle(caret_style)
            palette = editor.palette()
            palette.setColor(QPalette.ColorRole.Highlight, QColor("#ffffff"))
            palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#111111"))
            editor.setPalette(palette)
        self.editingFinished.connect(self._clear_arrow_focus)

    def stepBy(self, steps: int) -> None:
        super().stepBy(steps)
        self._clear_arrow_focus()
        # Windows may reselect the value after the native arrow click completes.
        QTimer.singleShot(0, self._clear_arrow_focus)

    def _clear_arrow_focus(self) -> None:
        editor = self.lineEdit()
        if editor is not None:
            editor.deselect()


class LightOptionsCheckBox(QCheckBox):
    """Keep the menu's checkbox indicators legible in dark OS themes.

    macOS may retain a dark native indicator when just the surrounding menu
    palette is forced light. Paint the indicator ourselves while leaving Qt in
    charge of the label, focus, tooltips and check/toggle behavior.
    """

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        indicator = self.style().subElementRect(
            QStyle.SubElement.SE_CheckBoxIndicator, option, self
        )
        if indicator.isEmpty():
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(indicator).adjusted(1.0, 1.0, -1.0, -1.0)
        checked = self.isChecked()
        painter.setBrush(QColor('#2563eb' if checked else '#ffffff'))
        painter.setPen(QPen(QColor('#2563eb' if checked else '#94a3b8'), 1.3))
        painter.drawRoundedRect(box, 3.5, 3.5)

        if checked:
            painter.setPen(QPen(
                QColor('#ffffff'), 2.2,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            ))
            tick = QPainterPath()
            tick.moveTo(box.left() + box.width() * 0.23, box.top() + box.height() * 0.52)
            tick.lineTo(box.left() + box.width() * 0.43, box.top() + box.height() * 0.72)
            tick.lineTo(box.left() + box.width() * 0.79, box.top() + box.height() * 0.29)
            painter.drawPath(tick)
        painter.end()


# ===============================================================================================
# Module: gui_3d
# Description: Interactive 3D view of the active sectors, drawn with OpenGL through pyqtgraph.
#              The volumes (airblock + flight level band) of each sector are merged into a stack
#              of layers and extruded, coloured with the same status colours as the 2D map, and
#              can be clicked to select the sector.
#              The view also shows the selected flight level as a plane, the map tiles on the
#              ground, the traffic at the selected time and the trajectories of the flights that
#              enter the selected sector in the current window (entry / exit points included).
# ===============================================================================================

# Item draw order (pyqtgraph draws lower depth values first). The traffic goes after the
# translucent volumes so the flights inside a sector are not tinted away by it.
GROUND_DEPTH = -30
OUTLINE_DEPTH = 0
VOLUME_DEPTH = 20
LEVEL_PLANE_DEPTH = 25
TRAFFIC_DEPTH = 30
LABEL_DEPTH = 100

# The ground is drawn first and without depth test: everything else is above it,
# so no z-fighting between the tiles, the ground and the footprints drawn on it.
GROUND_OPTIONS = {
    GL.GL_DEPTH_TEST: False,
    GL.GL_BLEND: True,
    GL.GL_CULL_FACE: False,
    "glBlendFunc": (GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA),
    "glDepthMask": (GL.GL_TRUE,),
}
# Lines and points hide each other properly and stay visible through the volumes.
SOLID_OPTIONS = {
    GL.GL_DEPTH_TEST: True,
    GL.GL_BLEND: True,
    GL.GL_CULL_FACE: False,
    "glBlendFunc": (GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA),
    "glDepthMask": (GL.GL_TRUE,),
}
# Translucent volumes are depth tested but do not write depth, so overlapping
# volumes blend instead of hiding each other depending on the draw order.
TRANSLUCENT_OPTIONS = {
    GL.GL_DEPTH_TEST: True,
    GL.GL_BLEND: True,
    GL.GL_CULL_FACE: False,
    "glBlendFunc": (GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA),
    "glDepthMask": (GL.GL_FALSE,),
}

TILE_SIZE = 256
TILE_MAX_ZOOM = 16  # Sharper tiles when the camera is close to the ground.
TILE_MAX_PIXELS = 3072
WIDE_TILE_MAX_PIXELS = 2048
# Limit concurrent map area per request to avoid excessive public tile downloads.
TILE_MAX_TILES = 48
WIDE_TILE_MAX_TILES = 25

# Upper limits of FL999 mean "unlimited": draw them up to FL660, the highest real limit.
UNLIMITED_LEVEL = 999
DISPLAY_CEILING = 660

DEFAULT_VERTICAL_SCALE = 10
# Detailed tiles cover the sectors plus GROUND_MARGIN; below them a wide, coarser layer
# (WIDE_GROUND_MARGIN times the sector area on each side) shows the surroundings like the 2D map.
GROUND_MARGIN = 0.18
WIDE_GROUND_MARGIN = 3.5
MAX_GROUND_LATITUDE = 80.0
TRAFFIC_LEAD = timedelta(minutes=8)
# Playback: between two time steps the aircraft glide to their new position instead of jumping.
# Steps longer than MAX_ANIMATED_STEP (or backwards, e.g. the loop back to 00:00) still jump.
ANIMATION_FRAME_MS = 33
ANIMATION_FILL = 0.92  # part of the playback interval used by the movement
MAX_ANIMATED_STEP = timedelta(minutes=30)
TRAIL_SECONDS = 180.0
SCENE_HINT = "Left-drag rotate · Right-drag pan · Wheel zoom · Click a sector to select it"
# Zoom bounds relative to the distance of the automatic Fit camera.  In particular,
# do not let wheel/trackpad zoom-out shrink the sectors into a distant sliver.
MIN_ZOOM_DISTANCE_FACTOR = 0.12   # closest view: ~8x the Fit magnification
MAX_ZOOM_DISTANCE_FACTOR = 1.65   # farthest view: 1.65x the Fit distance




def display_top(bottom_level: float, top_level: float) -> float:
    """Upper level used for drawing: unlimited tops are cut at DISPLAY_CEILING."""
    if top_level < UNLIMITED_LEVEL:
        return top_level
    return max(DISPLAY_CEILING, bottom_level + 20)


def level_text(level: float) -> str:
    return "UNL" if level >= UNLIMITED_LEVEL else f"FL{level:.0f}"


def view_projection(view) -> QMatrix4x4:
    """Projection x view matrix of a GLViewWidget (pyqtgraph 0.13 and 0.14 signatures)."""
    viewport = view.getViewport()
    try:
        projection = view.projectionMatrix(viewport, viewport)
    except TypeError:  # pyqtgraph < 0.14: projectionMatrix(region=None)
        projection = view.projectionMatrix(viewport)
    return projection * view.viewMatrix()


def _rgba(color: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    qcolor = QColor(color)
    return qcolor.redF(), qcolor.greenF(), qcolor.blueF(), alpha


def _pairs(points: np.ndarray) -> np.ndarray:
    """Consecutive points of a polyline as GL "lines" pairs."""
    if len(points) < 2:
        return np.zeros((0, 3), dtype=np.float32)
    pairs = np.empty((2 * (len(points) - 1), 3), dtype=np.float32)
    pairs[0::2] = points[:-1]
    pairs[1::2] = points[1:]
    return pairs


def _set_lines(item, pairs: np.ndarray, **kwargs) -> None:
    """GLLinePlotItem cannot draw an empty array; hide the item instead."""
    if len(pairs) == 0:
        item.setVisible(False)
        return
    item.setData(pos=pairs, **kwargs)
    item.setVisible(True)


def _set_points(item, points: np.ndarray, **kwargs) -> None:
    if len(points) == 0:
        item.setVisible(False)
        return
    item.setData(pos=points, **kwargs)
    item.setVisible(True)


# ==================================================================================================
# Class: _SectorGeometry
# Description: Everything the view needs to draw and pick one sector, built once per sector and
#              cached (the opening scheme only reorganises the same sectors through the day).
# ==================================================================================================
@dataclass
class _SectorGeometry:
    volumes: tuple
    layers: list[SectorLayer]
    mesh: PrismMesh
    pick_volumes: list[PickVolume]
    footprint: object
    bounds: tuple[float, float, float, float]
    bottom_level: float
    top_level: float
    label_anchor: tuple[float, float]
    display_top_level: float

    def matches(self, volumes) -> bool:
        return len(volumes) == len(self.volumes) and all(
            a is b for a, b in zip(volumes, self.volumes)
        )

    def footprint_at(self, flight_level: float):
        for layer in self.layers:
            if layer.contains_level(flight_level):
                return layer.footprint
        return None


@dataclass
class _SectorItems:
    geometry: _SectorGeometry
    mesh_item: object
    edge_item: object
    style: _Style | None = None


@dataclass
class _Label:
    position: tuple[float, float, float]
    text: str
    color: str
    priority: float
    bold: bool = False
    border: str | None = None
    pinned: bool = False  # kept inside the view instead of hidden when off-screen
    fill: str | None = None  # box colour (white when None)


# =============================================================================================
# Class: _LabelLayer
# Description: Draws the sector labels (and the flight level tag) as small boxes with QPainter
#              on top of the 3D scene, skipping labels that would overlap a more important one.
# =============================================================================================
class _LabelLayer(GLGraphicsItem):
    def __init__(self) -> None:
        super().__init__()
        self.labels: list[_Label] = []
        self.font = QFont("Arial", 8)
        self.font.setWeight(QFont.Weight.DemiBold)
        self.bold_font = QFont("Arial", 9)
        self.bold_font.setBold(True)
        self.setDepthValue(LABEL_DEPTH)

    def set_labels(self, labels: list[_Label]) -> None:
        self.labels = sorted(labels, key=lambda label: -label.priority)
        self.update()

    def paint(self) -> None:
        if not self.labels:
            return
        view = self.view()
        rect = QRectF(view.rect())
        to_viewport = QMatrix4x4()
        to_viewport.viewport(rect.left(), rect.bottom(), rect.width(), -rect.height())
        mvp = view_projection(view) * self.transform()
        painter = QPainter(view)
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
        )
        occupied: list[QRectF] = []
        for label in self.labels:
            clip = mvp.map(QVector4D(*label.position, 1.0))
            if clip.w() <= 1e-6:
                continue  # behind the camera
            ndc = QVector3D(clip.x() / clip.w(), clip.y() / clip.w(), clip.z() / clip.w())
            if not label.pinned and (abs(ndc.x()) > 1.05 or abs(ndc.y()) > 1.05 or abs(ndc.z()) > 1.0):
                continue
            point = to_viewport.map(ndc).toPointF()
            font = self.bold_font if label.bold else self.font
            metrics = QFontMetricsF(font)
            width = metrics.horizontalAdvance(label.text) + 10
            height = metrics.height() + 4
            box = QRectF(point.x() - width / 2, point.y() - height / 2, width, height)
            if label.pinned:
                margin = 6.0
                box.moveLeft(min(max(box.left(), margin), rect.width() - width - margin))
                box.moveTop(min(max(box.top(), margin), rect.height() - height - margin))
            if any(box.intersects(other) for other in occupied):
                continue
            occupied.append(box.adjusted(-2, -2, 2, 2))
            painter.setPen(
                QPen(QColor(label.border), 1.4) if label.border else QPen(QColor(255, 255, 255, 0))
            )
            painter.setBrush(
                QBrush(QColor(label.fill)) if label.fill else QBrush(QColor(255, 255, 255, 228))
            )
            painter.drawRoundedRect(box, 3, 3)
            painter.setFont(font)
            painter.setPen(QColor(label.color))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, label.text)
        painter.end()


# ============================================================================================
# Class: _SceneCanvas
# Description: GLViewWidget with click/hover signals, right-button panning and ray casting.
# ============================================================================================
class _SceneCanvas(gl.GLViewWidget):
    clicked = Signal(QPointF)
    hovered = Signal(QPointF)
    left = Signal()
    camera_changed = Signal()  # Zoom/pan/rotation: request sharper tiles after a debounce.
    viewport_resized = Signal()  # The sector card must follow the visible canvas, not the stack.

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        # Euler navigation keeps 'up' tied to the map rather than allowing roll.
        self.opts["rotationMethod"] = "euler"
        self.setMouseTracking(True)
        self.setBackgroundColor(QColor(BACKGROUND_COLOR))
        self._press_position: QPointF | None = None
        self.zoom_limits: tuple[float, float] | None = None
        self.osm_attribution = QLabel(OSM_ATTRIBUTION, self)
        self.osm_attribution.setOpenExternalLinks(True)
        self.osm_attribution.setStyleSheet(OSM_ATTRIBUTION_STYLE)
        self.osm_attribution.adjustSize()
        self.position_osm_attribution()

    def position_osm_attribution(self) -> None:
        label = self.osm_attribution
        label.move(max(5, self.width() - label.width() - 8),
                   max(5, self.height() - label.height() - 8))
        label.raise_()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.position_osm_attribution()
        self.camera_changed.emit()
        self.viewport_resized.emit()

    def set_zoom_reference(self, fit_distance: float) -> None:
        """Set allowed zoom range from the current Fit (may change with sector area)."""
        if not np.isfinite(fit_distance) or fit_distance <= 0:
            return
        self.zoom_limits = (
            fit_distance * MIN_ZOOM_DISTANCE_FACTOR,
            fit_distance * MAX_ZOOM_DISTANCE_FACTOR,
        )
        self._clamp_zoom()

    def limited_distance(self, distance: float) -> float:
        if self.zoom_limits is None:
            return distance
        minimum, maximum = self.zoom_limits
        return max(minimum, min(maximum, distance))

    def _clamp_zoom(self) -> None:
        """Correct a camera distance outside the Fit-relative zoom range."""
        previous = float(self.opts["distance"])
        clamped = self.limited_distance(previous)
        if clamped != previous:
            self.setCameraPosition(distance=clamped)

    def zoom_by_factor(self, factor: float) -> None:
        """One bounded zoom operation shared by mouse, trackpad and toolbar."""
        if not np.isfinite(factor) or factor <= 0:
            return
        current = float(self.opts["distance"])
        distance = self.limited_distance(current * factor)
        if abs(distance - current) > 1e-8:
            self.setCameraPosition(distance=distance)
            self.camera_changed.emit()

    def wheelEvent(self, event) -> None:
        """Constrain every mouse/trackpad scroll to the same distance bounds.

        GLViewWidget's default Ctrl+wheel changes *fov*, not camera distance;
        the toolbar cannot undo that change and the old distance clamp misses
        it. Handle all wheel events ourselves, keeping fov unchanged.
        """
        # A physical mouse normally reports 120 angle units per notch; a
        # macOS trackpad can supply only a few *pixels* per event. Applying
        # the same tiny per-unit factor to both made the trackpad appear inert.
        pixels = event.pixelDelta()
        angles = event.angleDelta()
        device = event.device()
        is_trackpad = (
            device is not None
            and device.type() == QInputDevice.DeviceType.TouchPad
        )
        # On both Windows and macOS, a physical mouse wheel is measured by
        # angleDelta (120 units/notch); using macOS' optional pixelDelta for
        # that same event previously changed its sensitivity dramatically.
        if is_trackpad and (pixels.y() or pixels.x()):
            steps = float(pixels.y() or pixels.x()) / 24.0
        elif angles.y() or angles.x():
            steps = float(angles.y() or angles.x()) / 120.0
        else:
            # Qt can supply a pixel-only wheel/gesture on either OS.
            steps = float(pixels.y() or pixels.x()) / 24.0
        if steps:
            # Identical 18%-per-step zoom used by the +/- toolbar buttons.
            self.zoom_by_factor(1.18 ** (-steps))
        event.accept()

    def event(self, event) -> bool:
        """Apply the same limits to native macOS pinch-to-zoom gestures."""
        if (event.type() == QEvent.Type.NativeGesture
                and event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture):
            # Qt reports an incremental change in magnification, e.g. +0.03.
            # Greater magnification means a *smaller* camera distance.
            scale = max(0.05, 1.0 + float(event.value()))
            self.zoom_by_factor(1.0 / scale)
            event.accept()
            return True
        return super().event(event)

    def orbit(self, azim: float, elev: float) -> None:
        """Orbit freely through 360° horizontally, keeping the camera above ground.

        Elevation can reach 0° (an eye-level, horizontal view of the sector)
        and 90° (top-down). Avoid negative elevation so dragging cannot flip
        the view upside down. Azimuth has no stop in either direction.
        """
        current_elev = float(self.opts["elevation"])
        allowed_elev = max(-current_elev, min(90.0 - current_elev, elev))
        if azim or allowed_elev:
            super().orbit(azim, allowed_elev)
            # Keep angles bounded numerically after repeated full rotations,
            # without introducing a discontinuity in the rendered orientation.
            self.opts["azimuth"] = float(self.opts["azimuth"]) % 360.0
            self.camera_changed.emit()

    def paintGL(self) -> None:
        # Translucent items switch depth writes off; restore it so the frame clear works.
        GL.glDepthMask(GL.GL_TRUE)
        super().paintGL()

    def mousePressEvent(self, event) -> None:
        self._press_position = event.position()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() == Qt.MouseButton.NoButton:
            self.hovered.emit(event.position())
            return
        if event.buttons() == Qt.MouseButton.RightButton:
            position = event.position()
            difference = position - getattr(self, "mousePos", position)
            self.mousePos = position
            self.pan(difference.x(), difference.y(), 0, relative="view-upright")
            self.camera_changed.emit()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        press = self._press_position
        self._press_position = None
        if (
            event.button() == Qt.MouseButton.LeftButton
            and press is not None
            and (event.position() - press).manhattanLength() < 5
        ):
            self.clicked.emit(event.position())
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event) -> None:
        self.left.emit()
        super().leaveEvent(event)

    def ray(self, position: QPointF) -> tuple[np.ndarray, np.ndarray]:
        """Origin and direction (world coordinates) of the ray under a widget position."""
        inverse, _ = view_projection(self).inverted()
        x = 2.0 * position.x() / max(1, self.width()) - 1.0
        y = 1.0 - 2.0 * position.y() / max(1, self.height())
        points = []
        for depth in (-1.0, 1.0):
            point = inverse.map(QVector4D(x, y, depth, 1.0))
            points.append(np.array([point.x(), point.y(), point.z()]) / point.w())
        return points[0], points[1] - points[0]


# ==================================================================================================
# Class: _TerrainTiles
# Description: Downloads OpenStreetMap tiles as the 2D map and stitches the ones covering
#              the scene into a single image, used as the texture of the ground.
# ==================================================================================================
class _TerrainTiles(QObject):
    changed = Signal()

    def __init__(self, max_pixels: int, max_tiles: int, cache_name: str, parent=None) -> None:
        super().__init__(parent)
        self.max_pixels = max_pixels
        self.max_tiles = max_tiles
        self._is_shutting_down = False
        self.network = QNetworkAccessManager(self)
        enable_osm_disk_cache(self.network, cache_name)
        self.cache: dict[tuple[int, int, int], QImage] = {}
        self.pending: dict[QNetworkReply, tuple[int, int, int]] = {}
        self.requested: set[tuple[int, int, int]] = set()
        self.queue: list[tuple[int, int, int]] = []
        self.area: tuple[int, int, int, int, int] | None = None
        self.image: QImage | None = None
        self.tiles_drawn = 0
        self.version = 0  # changes whenever the stitched image changes
        self._notify = QTimer(self)
        self._notify.setSingleShot(True)
        self._notify.setInterval(250)
        self._notify.timeout.connect(self.changed.emit)

    def mercator_bounds(self) -> tuple[float, float, float, float] | None:
        """(left, top, right, bottom) of the stitched image in normalised Mercator."""
        if self.area is None:
            return None
        zoom, x0, y0, x1, y1 = self.area
        tiles = 2 ** zoom
        return x0 / tiles, y0 / tiles, (x1 + 1) / tiles, (y1 + 1) / tiles

    def request(self, left: float, top: float, right: float, bottom: float) -> None:
        """Covers the normalised Mercator rectangle with the most detailed zoom that fits."""
        if self._is_shutting_down:
            return
        zoom = TILE_MAX_ZOOM
        while True:
            tiles = 2 ** zoom
            x0 = max(0, min(tiles - 1, int(left * tiles)))
            y0 = max(0, min(tiles - 1, int(top * tiles)))
            x1 = max(0, min(tiles - 1, int(right * tiles)))
            y1 = max(0, min(tiles - 1, int(bottom * tiles)))
            count = max(0, x1 - x0 + 1) * max(0, y1 - y0 + 1)
            too_large = count * TILE_SIZE * TILE_SIZE > self.max_pixels ** 2
            if zoom <= 1 or (not too_large and count <= self.max_tiles):
                break
            zoom -= 1
        area = (zoom, x0, y0, x1, y1)
        if area == self.area:
            return
        self.area = area
        self.image = QImage(
            (x1 - x0 + 1) * TILE_SIZE, (y1 - y0 + 1) * TILE_SIZE, QImage.Format.Format_RGBA8888
        )
        # Transparent until the tiles arrive, so the layer below stays visible meanwhile.
        self.image.fill(Qt.GlobalColor.transparent)
        self.tiles_drawn = 0
        self.version += 1
        self.queue = []
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                key = (zoom, x, y)
                if key in self.cache:
                    self._draw(key, self.cache[key])
                elif key not in self.requested:
                    self.queue.append(key)
        self._request_next()
        self.changed.emit()

    def _request_next(self) -> None:
        if self._is_shutting_down:
            return
        # At most six in-flight requests for this texture; do not bulk fetch
        # tiles outside the user-visible area or queue obsolete camera views.
        while len(self.pending) < 6 and self.queue:
            key = self.queue.pop(0)
            if key not in self.requested:
                self._download(key)

    def _download(self, key: tuple[int, int, int]) -> None:
        zoom, x, y = key
        request = osm_tile_request(zoom, x, y)
        reply = self.network.get(request)
        self.pending[reply] = key
        self.requested.add(key)
        reply.finished.connect(lambda r=reply: self._finished(r))

    def _finished(self, reply: QNetworkReply) -> None:
        if self._is_shutting_down:
            reply.deleteLater()
            return
        key = self.pending.pop(reply, None)
        if key is not None:
            self.requested.discard(key)
            image = QImage()
            if reply.error() == QNetworkReply.NetworkError.NoError and image.loadFromData(
                bytes(reply.readAll())
            ):
                self.cache[key] = image
                # Bound decoded in-memory images; Qt's disk cache is persistent.
                if len(self.cache) > 256:
                    oldest = next(iter(self.cache))
                    del self.cache[oldest]
                if self._draw(key, image):
                    self._notify.start()
        reply.deleteLater()
        self._request_next()

    def shutdown(self) -> None:
        """Cancel network I/O before Qt tears down the OpenGL canvas."""
        if self._is_shutting_down:
            return
        self._is_shutting_down = True
        self._notify.stop()
        self.queue.clear()
        for reply in tuple(self.pending):
            try:
                reply.finished.disconnect()
            except (RuntimeError, TypeError):
                pass
            try:
                reply.abort()
                reply.deleteLater()
            except RuntimeError:
                pass
        self.pending.clear()
        self.requested.clear()

    def _draw(self, key: tuple[int, int, int], tile: QImage) -> bool:
        if self.area is None or self.image is None:
            return False
        zoom, x0, y0, x1, y1 = self.area
        tile_zoom, x, y = key
        if tile_zoom != zoom or not (x0 <= x <= x1 and y0 <= y <= y1):
            return False
        painter = QPainter(self.image)
        painter.drawImage((x - x0) * TILE_SIZE, (y - y0) * TILE_SIZE, tile)
        painter.end()
        self.tiles_drawn += 1
        self.version += 1
        return True


@dataclass
class _ViewState:
    primary: list = field(default_factory=list)
    context: list = field(default_factory=list)
    flight_level: int = 0
    statuses: dict[str, str] = field(default_factory=dict)
    selected: str | None = None
    entries: list = field(default_factory=list)
    window: tuple[datetime, datetime] | None = None
    overlays_visible: bool = True
    # Vertical section: the line A->B (scene coordinates) and, while drawing it, the first point.
    section: SectionLine | None = None
    section_start: tuple[float, float] | None = None
    # Moment at which the traffic is drawn: the window start, or in between while animating.
    traffic_time: datetime | None = None


# ==================================================================================================
# Class: SectorMap3DView
# Description: 3D counterpart of SectorMapView with the same public interface (set_sectors,
#              set_sector_statuses, highlight_sector, fit_to_sectors, zoom_in, zoom_out and the
#              sector_clicked signal) plus the traffic inputs (set_trajectories, show_entries).
#              Updates are coalesced and only applied while the view is visible.
# ==================================================================================================
class SectorMap3DView(QWidget):
    sector_clicked = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.state = _ViewState()
        self._is_shutting_down = False
        self.projection: SceneProjection | None = None
        self.geometry_cache: dict[str, _SectorGeometry] = {}
        self.sector_items: dict[str, _SectorItems] = {}
        self.trajectories: list = []
        self.traffic: TrafficIndex | None = None
        self.scene_bounds: tuple[float, float, float, float] | None = None
        self.fitted_bounds: tuple[float, float, float, float] | None = None
        self.reserved_right_px = 0
        self._card_camera_pending = False
        self._card_camera_timer = QTimer(self)
        self._card_camera_timer.setSingleShot(True)
        self._card_camera_timer.timeout.connect(self._fit_card_after_layout)
        self.max_level = 0.0
        self.dirty: set[str] = set()
        self.hover_position: QPointF | None = None
        self.traffic_count = 0
        self.flight_count = 0
        self.ground_key: tuple | None = None
        self.terrain_versions: dict[int, int] = {}
        self.terrain_camera_timer = QTimer(self)
        self.terrain_camera_timer.setSingleShot(True)
        self.terrain_camera_timer.setInterval(220)
        self.terrain_camera_timer.timeout.connect(self.refresh_visible_terrain)

        self.update_timer = QTimer(self)
        self.update_timer.setSingleShot(True)
        self.update_timer.setInterval(0)
        self.update_timer.timeout.connect(self.apply_updates)
        self.hover_timer = QTimer(self)
        self.hover_timer.setSingleShot(True)
        self.hover_timer.setInterval(70)
        self.hover_timer.timeout.connect(self.update_hover)
        # Last traffic / sector flights drawn, reused by the vertical section
        # (scene x, y and flight level; see update_traffic / update_flights).
        self.section_traffic: tuple | None = None
        self.section_trails = np.zeros((0, 3))
        self.section_paths: list[tuple[np.ndarray, bool]] = []
        self.section_markers: list[tuple[np.ndarray, str]] = []
        self.section_cache: dict[str, tuple] = {}
        # Playback animation (see set_playback / show_entries).
        self.playback_interval_ms = 0
        self.animation: tuple[datetime, datetime, float] | None = None  # from, to, duration ms
        self.animation_clock = QElapsedTimer()
        self.animation_timer = QTimer(self)
        self.animation_timer.setInterval(ANIMATION_FRAME_MS)
        self.animation_timer.timeout.connect(self.animation_step)

        self.build_ui()
        self.build_scene()
        self.terrain_wide = _TerrainTiles(
            WIDE_TILE_MAX_PIXELS, WIDE_TILE_MAX_TILES, "3d-wide", self
        )
        self.terrain = _TerrainTiles(
            TILE_MAX_PIXELS, TILE_MAX_TILES, "3d-detail", self
        )
        # Drawn in this order: the coarse wide layer first, the detailed one on top.
        self.terrain_layers = [
            (self.terrain_wide, self.terrain_wide_item),
            (self.terrain, self.terrain_item),
        ]
        for tiles, _ in self.terrain_layers:
            tiles.changed.connect(self.update_terrain_texture)
        self.canvas.camera_changed.connect(self.terrain_camera_timer.start)

    def shutdown(self) -> None:
        """Quiesce drawing and downloads before the OpenGL widget is deleted."""
        if self._is_shutting_down:
            return
        self._is_shutting_down = True
        for timer in (
            self._card_camera_timer, self.terrain_camera_timer,
            self.update_timer, self.hover_timer, self.animation_timer,
        ):
            timer.stop()
        self.animation = None
        if self.section_window is not None:
            self.set_section_window(False)
        self.terrain.shutdown()
        self.terrain_wide.shutdown()
        self.canvas.setUpdatesEnabled(False)
        # Free pyqtgraph's scene references while its GL context is still
        # alive, on the GUI thread (Qt's QOpenGLWidget cleanup requirement).
        # The QOpenGLWidget itself is destroyed synchronously by the switcher.
        canvas = self.canvas
        if canvas.isValid():
            canvas.makeCurrent()
            try:
                for item in tuple(canvas.items):
                    canvas.removeItem(item)
            finally:
                canvas.doneCurrent()
        canvas.hide()

    # ------------------------------------------------------------------
    # Widgets
    # ------------------------------------------------------------------
    def build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        # The 3D controls live in a popup anchored beside the 2D/3D switch,
        # rather than taking up a second toolbar row above the map.
        # SectorMapSwitcher installs this panel in its 3D options menu.
        self.options_panel = QWidget()
        self.options_panel.setObjectName("viewOptionsPanel")
        # Explicit colors for this popup only: no dark/system palette bleed-through.
        # QWidgetAction embeds it in a QMenu, which may otherwise be dark on macOS.
        self.options_panel.setStyleSheet(
            styles.THREED_OPTIONS_PANEL_QSS
        )
        self.options_panel.setMinimumWidth(260)
        options_layout = QVBoxLayout(self.options_panel)
        options_layout.setContentsMargins(14, 12, 14, 12)
        options_layout.setSpacing(7)
        layers_title = QLabel("Layers")
        layers_title.setStyleSheet(styles.OPTIONS_GROUP_TITLE_QSS)
        options_layout.addWidget(layers_title)
        self.all_levels_input = LightOptionsCheckBox("All levels")
        self.all_levels_input.setChecked(True)
        self.level_plane_input = LightOptionsCheckBox("FL plane")
        self.level_plane_input.setChecked(True)
        self.terrain_input = LightOptionsCheckBox("OpenStreetMap")
        self.terrain_input.setToolTip("OpenStreetMap cartography on the ground (internet needed for uncached areas).")
        self.terrain_input.setChecked(True)
        self.traffic_input = LightOptionsCheckBox("Traffic")
        self.traffic_input.setChecked(True)
        self.trails_input = LightOptionsCheckBox("Trails")
        self.trails_input.setChecked(True)
        self.flights_input = LightOptionsCheckBox("Sector flights")
        self.flights_input.setChecked(True)
        for checkbox, flag in (
            (self.all_levels_input, "sectors"),
            (self.level_plane_input, "level"),
            (self.terrain_input, "ground"),
            (self.traffic_input, "traffic"),
            (self.trails_input, "traffic"),
            (self.flights_input, "flights"),
        ):
            checkbox.toggled.connect(lambda _checked, f=flag: self.mark_dirty(f))
            options_layout.addWidget(checkbox)

        options_layout.addSpacing(4)
        vertical_row = QHBoxLayout()
        vertical_row.setSpacing(10)
        vertical_row.addWidget(QLabel("Vertical ×"))
        self.vertical_scale_input = OptionsSpinBox()
        self.vertical_scale_input.setRange(1, 60)
        self.vertical_scale_input.setValue(DEFAULT_VERTICAL_SCALE)
        self.vertical_scale_input.valueChanged.connect(lambda _value: self.mark_dirty("scale"))
        vertical_row.addWidget(self.vertical_scale_input)
        vertical_row.addStretch()
        options_layout.addLayout(vertical_row)
        options_layout.addSpacing(5)

        views_title = QLabel("View")
        views_title.setStyleSheet(styles.OPTIONS_GROUP_TITLE_QSS)
        options_layout.addWidget(views_title)
        view_buttons = QHBoxLayout()
        view_buttons.setSpacing(6)
        self.top_view_button = QPushButton("Top")
        self.top_view_button.setObjectName("mapButton")
        self.top_view_button.clicked.connect(lambda: self.set_view_angle(90.0))
        self.tilted_view_button = QPushButton("Tilted")
        self.tilted_view_button.setObjectName("mapButton")
        self.tilted_view_button.clicked.connect(lambda: self.set_view_angle(35.0))
        self.side_view_button = QPushButton("Side")
        self.side_view_button.setObjectName("mapButton")
        self.side_view_button.setToolTip("Horizontal view (0° elevation); drag to orbit 360°")
        self.side_view_button.clicked.connect(
            lambda: self.set_view_angle(0.0, preserve_azimuth=True)
        )
        self.section_button = QPushButton("Section")
        self.section_button.setObjectName("mapButton")
        self.section_button.setCheckable(True)
        self.section_button.toggled.connect(self.section_mode_toggled)
        self.section_button.setStyleSheet(
            styles.SECTION_BUTTON_CHECKED_QSS
        )
        for button in (
            self.section_button, self.top_view_button,
            self.tilted_view_button, self.side_view_button,
        ):
            view_buttons.addWidget(button)
        options_layout.addLayout(view_buttons)

        self.canvas = _SceneCanvas(self)
        self.canvas.setMinimumHeight(110)
        self.canvas.clicked.connect(self.canvas_clicked)
        self.canvas.hovered.connect(self.canvas_hovered)
        self.canvas.left.connect(self.hover_timer.stop)
        self.section_view = SectionProfileView()
        self.section_view.sector_clicked.connect(self.sector_clicked.emit)
        self.section_view.close_requested.connect(self.clear_section)
        self.section_view.corridor_changed.connect(lambda _value: self.mark_dirty("section"))
        self.section_view.expand_toggled.connect(self.set_section_expanded)
        self.section_view.window_toggled.connect(self.set_section_window)
        self.section_view.hide()
        self.section_window: SectionWindow | None = None
        self.splitter = GripSplitter()
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.canvas)
        self.splitter.addWidget(self.section_view)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        layout.addWidget(self.splitter, 1)

        footer = QHBoxLayout()
        # Hide the permanent mouse-navigation hint to keep the map footer clean.
        # Section-mode instructions still appear here while drawing A/B.
        self.footer_hint = ElidedLabel("")
        self.footer_hint.setObjectName("hint")
        self.footer_hint.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        footer.addWidget(self.footer_hint, 1)
        self.footer_hint.hide()
        self.flight_legend = QLabel(
            f"<span style='color:{ENTRY_COLOR}'>●</span> Entry &nbsp; "
            f"<span style='color:{EXIT_COLOR}'>●</span> Exit &nbsp; "
            f"<span style='color:{FLIGHT_INSIDE_COLOR}'>━</span> Trajectory inside sector &nbsp; "
            f"<span style='color:{CONTEXT_STYLE.edge}'>■</span> Other levels"
        )
        self.flight_legend.setObjectName("hint")
        footer.addWidget(self.flight_legend)
        layout.addLayout(footer)

    def build_scene(self) -> None:
        canvas = self.canvas
        self.ground_item = gl.GLMeshItem(
            meshdata=gl.MeshData(vertexes=np.zeros((3, 3)), faces=np.array([[0, 1, 2]])),
            color=_rgba(GROUND_COLOR), smooth=False, glOptions=GROUND_OPTIONS,
        )
        self.ground_item.setDepthValue(GROUND_DEPTH)
        self.terrain_wide_item = gl.GLImageItem(
            np.zeros((2, 2, 4), dtype=np.ubyte), smooth=True, glOptions=GROUND_OPTIONS
        )
        self.terrain_wide_item.setDepthValue(GROUND_DEPTH + 1)
        self.terrain_item = gl.GLImageItem(
            np.zeros((2, 2, 4), dtype=np.ubyte), smooth=True, glOptions=GROUND_OPTIONS
        )
        self.terrain_item.setDepthValue(GROUND_DEPTH + 2)
        self.graticule_item = gl.GLLinePlotItem(mode="lines", glOptions=GROUND_OPTIONS)
        self.graticule_item.setDepthValue(GROUND_DEPTH + 3)
        self.footprint_item = gl.GLLinePlotItem(mode="lines", glOptions=GROUND_OPTIONS)
        self.footprint_item.setDepthValue(GROUND_DEPTH + 4)

        self.level_plane_item = gl.GLMeshItem(
            meshdata=gl.MeshData(vertexes=np.zeros((3, 3)), faces=np.array([[0, 1, 2]])),
            color=_rgba(LEVEL_PLANE_COLOR, 0.07), smooth=False, glOptions=TRANSLUCENT_OPTIONS,
        )
        self.level_plane_item.setDepthValue(LEVEL_PLANE_DEPTH)
        self.level_cut_item = gl.GLLinePlotItem(mode="lines", glOptions=SOLID_OPTIONS)
        self.level_cut_item.setDepthValue(OUTLINE_DEPTH + 1)

        self.traffic_item = gl.GLScatterPlotItem(pxMode=True, glOptions=SOLID_OPTIONS)
        self.traffic_item.setDepthValue(TRAFFIC_DEPTH)
        self.trail_item = gl.GLLinePlotItem(mode="lines", glOptions=TRANSLUCENT_OPTIONS)
        self.trail_item.setDepthValue(TRAFFIC_DEPTH - 1)
        self.path_item = gl.GLLinePlotItem(mode="lines", glOptions=SOLID_OPTIONS)
        self.path_item.setDepthValue(TRAFFIC_DEPTH)
        self.inside_item = gl.GLLinePlotItem(mode="lines", glOptions=SOLID_OPTIONS)
        self.inside_item.setDepthValue(TRAFFIC_DEPTH + 1)
        self.marker_item = gl.GLScatterPlotItem(pxMode=True, glOptions=SOLID_OPTIONS)
        self.marker_item.setDepthValue(TRAFFIC_DEPTH + 2)

        # Vertical section: line on the ground and a translucent vertical "curtain" above it.
        self.section_line_item = gl.GLLinePlotItem(mode="lines", glOptions=SOLID_OPTIONS)
        self.section_line_item.setDepthValue(TRAFFIC_DEPTH + 3)
        self.section_curtain_item = gl.GLMeshItem(
            meshdata=gl.MeshData(vertexes=np.zeros((3, 3)), faces=np.array([[0, 1, 2]])),
            color=_rgba(SECTION_COLOR, 0.13), smooth=False, glOptions=TRANSLUCENT_OPTIONS,
        )
        self.section_curtain_item.setDepthValue(LEVEL_PLANE_DEPTH + 1)

        self.label_layer = _LabelLayer()

        for item in (
            self.ground_item, self.terrain_wide_item, self.terrain_item, self.graticule_item,
            self.footprint_item,
            self.level_plane_item, self.level_cut_item, self.traffic_item, self.trail_item,
            self.path_item, self.inside_item, self.marker_item, self.section_line_item,
            self.section_curtain_item, self.label_layer,
        ):
            item.setVisible(False)
            canvas.addItem(item)
        self.label_layer.setVisible(True)
        # Items whose height must follow the vertical exaggeration.
        self.scaled_items = [
            self.level_plane_item, self.level_cut_item, self.traffic_item, self.trail_item,
            self.path_item,
            self.inside_item, self.marker_item, self.section_line_item, self.section_curtain_item,
            self.label_layer,
        ]

    # ------------------------------------------------------------------
    # Public interface (mirrors SectorMapView)
    # ------------------------------------------------------------------
    def set_sectors(self, sectors, flight_level: int, context_sectors=None) -> None:
        primary = list(sectors)
        names = {sector.name for sector in primary}
        self.state.primary = primary
        self.state.context = [
            sector for sector in (context_sectors or []) if sector.name not in names
        ]
        self.state.flight_level = flight_level
        self.state.statuses = {}
        self.state.selected = None
        self.mark_dirty("sectors", "level", "colors", "labels")

    def set_sector_statuses(self, statuses: dict[str, str]) -> None:
        self.state.statuses = dict(statuses)
        self.mark_dirty("colors", "labels")

    def highlight_sector(self, sector_name: str | None) -> None:
        self.state.selected = sector_name
        self.mark_dirty("colors", "labels", "flights")

    def set_sector_overlays_visible(self, visible: bool) -> None:
        """Hide the sector volumes/labels (window without entries), like the 2D map."""
        if visible != self.state.overlays_visible:
            self.state.overlays_visible = visible
            self.mark_dirty("visibility", "labels")

    def set_trajectories(self, trajectories) -> None:
        """New data loaded: forget the cached geometry and the traffic index."""
        self.trajectories = list(trajectories)
        self.traffic = None
        self.stop_animation()
        self.clear_section()  # its coordinates depend on the projection, which is rebuilt
        self.projection = None
        self.geometry_cache.clear()
        self.fitted_bounds = None
        self.canvas.zoom_limits = None  # recompute bounds for the next sector dataset
        self.ground_key = None
        self.terrain_versions.clear()  # the texture placement depends on the projection
        for items in self.sector_items.values():
            self.canvas.removeItem(items.mesh_item)
            self.canvas.removeItem(items.edge_item)
        self.sector_items.clear()
        self.mark_dirty("sectors", "level", "colors", "labels", "traffic", "flights", "ground")

    def show_entries(self, sector_name, entries, start: datetime, end: datetime) -> None:
        """Window shown in the GUI and the entries of the selected sector in it."""
        window = (start, end)
        if window != self.state.window:
            previous = self.state.traffic_time
            self.state.window = window
            step = start - previous if previous is not None else None
            if (
                self.playback_interval_ms > 0
                and step is not None
                and timedelta(0) < step <= MAX_ANIMATED_STEP
                and self.isVisible()
                and self.traffic_input.isChecked()
                and self.projection is not None
            ):
                # Glide from where the aircraft are drawn now (maybe mid-animation).
                self.start_animation(previous, start)
            else:
                self.stop_animation()
                self.state.traffic_time = start
        self.state.entries = list(entries) if sector_name else []
        # The aircraft of the selected sector are highlighted, so redraw the traffic too.
        self.mark_dirty("traffic", "flights")

    def set_playback(self, interval_ms: int) -> None:
        """Time step period of the GUI playback in ms; 0 when stopped (aircraft jump)."""
        self.playback_interval_ms = max(0, int(interval_ms))
        if not self.playback_interval_ms:
            self.stop_animation()

    def fit_to_sectors(self) -> None:
        self.fit_camera(elevation=35.0)

    def set_card_reserved_space(self, pixels: int) -> None:
        """Keep sector volumes left of the floating information card.

        The GL models, map tiles and click targets remain in scene coordinates;
        only the camera is reframed. The card itself stays in the same place.
        """
        pixels = max(0, int(pixels))
        if pixels == self.reserved_right_px:
            return
        self.reserved_right_px = pixels
        if not pixels:
            # Closing the overlay must preserve the user's current camera,
            # especially its wheel/trackpad zoom and chosen orbit angle.
            self._card_camera_timer.stop()
            self._card_camera_pending = False
            return
        self._card_camera_pending = True
        # Switching pages may not have laid out the OpenGL canvas yet.
        # Reframe on the next GUI tick using its final viewport dimensions.
        self._card_camera_timer.start(0)

    def _fit_card_after_layout(self) -> None:
        if self.isVisible() and self.canvas.width() > 10 and self.canvas.height() > 10:
            self.fit_camera(
                elevation=float(self.canvas.opts["elevation"]),
                azimuth=float(self.canvas.opts["azimuth"]),
            )
            self._card_camera_pending = False

    def zoom_in(self) -> None:
        self.canvas.zoom_by_factor(1.0 / 1.18)

    def zoom_out(self) -> None:
        self.canvas.zoom_by_factor(1.18)

    def set_view_angle(self, elevation: float, *, preserve_azimuth: bool = False) -> None:
        azimuth = float(self.canvas.opts["azimuth"]) if preserve_azimuth else -90.0
        self.canvas.setCameraPosition(elevation=elevation, azimuth=azimuth)
        self.canvas.camera_changed.emit()

    # ------------------------------------------------------------------
    # Update scheduling
    # ------------------------------------------------------------------
    def mark_dirty(self, *flags: str) -> None:
        self.dirty.update(flags)
        if self.isVisible():
            self.update_timer.start()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self.dirty:
            self.update_timer.start()
        # If the card was closed while 3D was hidden, restore its full
        # viewport here rather than keeping the old shifted camera.
        if self._card_camera_pending:
            self._card_camera_timer.start(0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.reserved_right_px:
            self._card_camera_timer.start(0)

    def apply_updates(self) -> None:
        if not self.isVisible() or not self.dirty:
            return
        dirty, self.dirty = self.dirty, set()
        if "sectors" in dirty:
            self.update_sectors()
            dirty |= {"ground", "level", "colors", "labels", "traffic", "scale", "visibility"}
        if self.projection is None:
            return
        if "ground" in dirty:
            self.update_ground()
        if "level" in dirty or "scale" in dirty:
            self.update_level_plane()
        if "colors" in dirty:
            self.update_colors()
        if "visibility" in dirty:
            for items in self.sector_items.values():
                items.mesh_item.setVisible(self.state.overlays_visible)
                items.edge_item.setVisible(self.state.overlays_visible)
        if "traffic" in dirty:
            self.update_traffic()
        if "flights" in dirty or "traffic" in dirty:
            self.update_flights()
        if "labels" in dirty or "level" in dirty:
            self.update_labels()
        if "scale" in dirty:
            self.update_scale()
        if dirty & {"section", "sectors", "level", "colors", "traffic", "flights", "visibility"}:
            self.update_section()
        self.update_status_text()
        self.canvas.update()

    # ------------------------------------------------------------------
    # Sectors
    # ------------------------------------------------------------------
    def displayed_sectors(self) -> list:
        if self.all_levels_input.isChecked():
            return self.state.primary + self.state.context
        return list(self.state.primary)

    def ensure_projection(self, sectors) -> None:
        if self.projection is not None:
            return
        bounds = [
            volume.polygon.bounds
            for sector in sectors
            for volume in sector.volumes
            if not volume.polygon.is_empty
        ]
        if not bounds:
            return
        bounds = np.asarray(bounds)
        self.projection = SceneProjection(
            (bounds[:, 0].min() + bounds[:, 2].max()) / 2,
            (bounds[:, 1].min() + bounds[:, 3].max()) / 2,
        )

    def sector_geometry(self, sector) -> _SectorGeometry | None:
        cached = self.geometry_cache.get(sector.name)
        if cached is not None and cached.matches(sector.volumes):
            return cached
        projection = self.projection
        layers = stack_layers(
            [
                (projection.project_geometry(volume.polygon), volume.bottom_level, volume.top_level)
                for volume in sector.volumes
                if not volume.polygon.is_empty
            ]
        )
        if not layers:
            return None
        meshes, picks = [], []
        for layer in layers:
            z_bottom = float(projection.z(layer.bottom_level))
            z_top = float(projection.z(display_top(layer.bottom_level, layer.top_level)))
            meshes.append(prism_mesh(layer.footprint, z_bottom, z_top))
            picks.append(PickVolume(sector.name, layer.footprint, z_bottom, z_top))
        footprint = unary_union([layer.footprint for layer in layers])
        largest = max(polygon_parts(footprint), key=lambda part: part.area)
        try:
            anchor = polylabel(largest, tolerance=0.5)
        except Exception:
            anchor = largest.representative_point()
        geometry = _SectorGeometry(
            volumes=tuple(sector.volumes),
            layers=layers,
            mesh=PrismMesh.concatenate(meshes),
            pick_volumes=picks,
            footprint=footprint,
            bounds=footprint.bounds,
            bottom_level=layers[0].bottom_level,
            top_level=max(layer.top_level for layer in layers),
            label_anchor=(anchor.x, anchor.y),
            display_top_level=max(
                display_top(layer.bottom_level, layer.top_level) for layer in layers
            ),
        )
        self.geometry_cache[sector.name] = geometry
        return geometry

    def update_sectors(self) -> None:
        displayed = self.displayed_sectors()
        self.ensure_projection(displayed)
        if self.projection is None:
            return
        wanted: dict[str, _SectorGeometry] = {}
        for sector in displayed:
            geometry = self.sector_geometry(sector)
            if geometry is not None:
                wanted[sector.name] = geometry
        for name in list(self.sector_items):
            if wanted.get(name) is not self.sector_items[name].geometry:
                items = self.sector_items.pop(name)
                self.canvas.removeItem(items.mesh_item)
                self.canvas.removeItem(items.edge_item)
        for name, geometry in wanted.items():
            if name in self.sector_items:
                continue
            mesh = geometry.mesh
            mesh_item = gl.GLMeshItem(
                meshdata=gl.MeshData(
                    vertexes=mesh.vertices,
                    faces=mesh.faces,
                    faceColors=np.zeros((len(mesh.faces), 4), dtype=np.float32),
                ),
                smooth=False, computeNormals=False, glOptions=TRANSLUCENT_OPTIONS,
            )
            mesh_item.setDepthValue(VOLUME_DEPTH)
            edge_item = gl.GLLinePlotItem(
                pos=mesh.edges, mode="lines", antialias=True, glOptions=SOLID_OPTIONS
            )
            edge_item.setDepthValue(OUTLINE_DEPTH)
            self.canvas.addItem(mesh_item)
            self.canvas.addItem(edge_item)
            self.sector_items[name] = _SectorItems(geometry, mesh_item, edge_item)
            self.scale_item(mesh_item)
            self.scale_item(edge_item)

        if wanted:
            bounds = np.array([geometry.bounds for geometry in wanted.values()])
            self.scene_bounds = (
                float(bounds[:, 0].min()), float(bounds[:, 1].min()),
                float(bounds[:, 2].max()), float(bounds[:, 3].max()),
            )
            self.max_level = max(geometry.display_top_level for geometry in wanted.values())
        primary_names = [sector.name for sector in self.state.primary]
        primary_bounds = [
            wanted[name].bounds for name in primary_names if name in wanted
        ] or [geometry.bounds for geometry in wanted.values()]
        if primary_bounds:
            bounds = np.array(primary_bounds)
            fit_bounds = (
                float(bounds[:, 0].min()), float(bounds[:, 1].min()),
                float(bounds[:, 2].max()), float(bounds[:, 3].max()),
            )
            # Re-centre only when the area changes (another centre, new data), not on
            # every time step, so the camera the user chose is kept while browsing.
            if self.fitted_bounds is None or not np.allclose(fit_bounds, self.fitted_bounds, atol=1.0):
                self.fitted_bounds = fit_bounds
                self.fit_camera(elevation=35.0)

    def style_for(self, name: str) -> _Style:
        if name not in {sector.name for sector in self.state.primary}:
            return CONTEXT_STYLE
        status = self.state.statuses.get(name)
        if name == self.state.selected:
            return SELECTED_STYLES.get(status, SELECTED_STYLES[None])
        style = STATUS_STYLES.get(status, STATUS_STYLES[None])
        if self.state.selected is not None:
            style = replace(
                style,
                fill_alpha=style.fill_alpha * UNSELECTED_FADE,
                edge_alpha=style.edge_alpha * UNSELECTED_FADE,
            )
        return style

    def update_colors(self) -> None:
        for name, items in self.sector_items.items():
            style = self.style_for(name)
            if items.style == style:
                continue
            items.style = style
            geometry = items.geometry
            red, green, blue, _ = _rgba(style.fill)
            colors = np.empty((len(geometry.mesh.shade), 4), dtype=np.float32)
            colors[:, 0] = red * geometry.mesh.shade
            colors[:, 1] = green * geometry.mesh.shade
            colors[:, 2] = blue * geometry.mesh.shade
            colors[:, 3] = style.fill_alpha
            meshdata = items.mesh_item.opts["meshdata"]
            meshdata.setFaceColors(colors)
            items.mesh_item.meshDataChanged()
            items.edge_item.setData(color=_rgba(style.edge, style.edge_alpha), width=style.edge_width)
            # Selected sector drawn last among the volumes so its colour dominates.
            items.mesh_item.setDepthValue(
                VOLUME_DEPTH + (2 if name == self.state.selected else 0)
            )

    def update_labels(self) -> None:
        if self.projection is None:
            return
        labels = []
        for sector in self.state.primary if self.state.overlays_visible else []:
            geometry = self.geometry_cache.get(sector.name)
            if geometry is None or sector.name not in self.sector_items:
                continue
            selected = sector.name == self.state.selected
            status = self.state.statuses.get(sector.name)
            style = self.style_for(sector.name)
            x, y = geometry.label_anchor
            area = (geometry.bounds[2] - geometry.bounds[0]) * (geometry.bounds[3] - geometry.bounds[1])
            labels.append(
                _Label(
                    position=(x, y, float(self.projection.z(geometry.display_top_level))),
                    text=sector.name,
                    color=style.text,
                    priority=(1e12 if selected else 0) + (1e9 if status else 0) + area,
                    bold=selected,
                    border=style.edge if selected else None,
                )
            )
        if self.level_plane_input.isChecked() and self.scene_bounds is not None:
            min_x, min_y, _, max_y = self.scene_bounds
            labels.append(
                _Label(
                    position=(
                        min_x, (min_y + max_y) / 2, float(self.projection.z(self.state.flight_level))
                    ),
                    text=f"FL{self.state.flight_level}",
                    color=LEVEL_PLANE_COLOR,
                    priority=2e12,
                    bold=True,
                    border=LEVEL_PLANE_COLOR,
                    pinned=True,
                )
            )
        line = self.state.section
        if line is not None:
            top = float(self.projection.z(max(self.max_level, 100.0)))
            for text, x, y in (("A", line.ax, line.ay), ("B", line.bx, line.by)):
                labels.append(
                    _Label(
                        position=(x, y, top), text=text, color="#ffffff", priority=3e12,
                        bold=True, border=SECTION_COLOR, fill=SECTION_COLOR,
                    )
                )
        self.label_layer.set_labels(labels)

    # ------------------------------------------------------------------
    # Ground, flight level plane, vertical scale
    # ------------------------------------------------------------------
    def ground_rectangle(self, margin: float = GROUND_MARGIN) -> tuple[float, float, float, float] | None:
        if self.scene_bounds is None:
            return None
        min_x, min_y, max_x, max_y = self.scene_bounds
        margin = margin * max(max_x - min_x, max_y - min_y, 1.0)
        return min_x - margin, min_y - margin, max_x + margin, max_y + margin

    def wide_ground_rectangle(self) -> tuple[float, float, float, float] | None:
        """Area of the coarse background map, kept away from the Mercator poles."""
        rectangle = self.ground_rectangle(WIDE_GROUND_MARGIN)
        if rectangle is None or self.projection is None:
            return None
        min_x, min_y, max_x, max_y = rectangle
        _, limits = mercator(0.0, np.array([-MAX_GROUND_LATITUDE, MAX_GROUND_LATITUDE]))
        _, (south, north) = self.projection.from_mercator(0.0, limits)
        return min_x, max(min_y, float(south)), max_x, min(max_y, float(north))

    def update_ground(self) -> None:
        rectangle = self.ground_rectangle()
        wide = self.wide_ground_rectangle()
        if rectangle is None or wide is None:
            return
        # Called on every sector change (e.g. each time step): only redo it when it changes.
        key = (
            rectangle,
            tuple(sector.name for sector in self.state.primary),
            self.terrain_input.isChecked(),
        )
        if key == self.ground_key:
            return
        self.ground_key = key
        min_x, min_y, max_x, max_y = wide
        self.ground_item.setMeshData(
            vertexes=np.array(
                [[min_x, min_y, 0], [max_x, min_y, 0], [max_x, max_y, 0], [min_x, max_y, 0]],
                dtype=np.float32,
            ),
            faces=np.array([[0, 1, 2], [0, 2, 3]], dtype=np.uint32),
        )
        self.ground_item.setVisible(True)

        # Graticule over the whole ground: every 1, 2 or 5 degrees depending on its size.
        projection = self.projection
        corner_mx, corner_my = projection.to_mercator(
            np.array([min_x, max_x]), np.array([min_y, max_y])
        )
        longitudes = np.degrees(corner_mx * 2 * np.pi) - 180.0
        latitudes = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2 * corner_my))))
        extent = max(np.ptp(longitudes), np.ptp(latitudes))
        step = 1 if extent < 25 else 2 if extent < 50 else 5
        pairs = []
        samples = np.linspace(0, 1, 32)
        for longitude in np.arange(np.ceil(longitudes.min() / step) * step, longitudes.max(), step):
            lat = latitudes.min() + samples * np.ptp(latitudes)
            x, y = projection.xy(np.full_like(lat, longitude * 60), lat * 60)
            pairs.append(_pairs(np.column_stack((x, y, np.zeros_like(x)))))
        for latitude in np.arange(np.ceil(latitudes.min() / step) * step, latitudes.max(), step):
            lon = longitudes.min() + samples * np.ptp(longitudes)
            x, y = projection.xy(lon * 60, np.full_like(lon, latitude * 60))
            pairs.append(_pairs(np.column_stack((x, y, np.zeros_like(x)))))
        _set_lines(
            self.graticule_item,
            np.concatenate(pairs) if pairs else np.zeros((0, 3)),
            color=_rgba(GRATICULE_COLOR, 0.35), width=1.0,
        )

        # Footprints of the coloured sectors projected on the ground.
        footprints = [
            self.geometry_cache[sector.name].footprint
            for sector in self.state.primary
            if sector.name in self.geometry_cache
        ]
        _set_lines(
            self.footprint_item,
            np.concatenate([outline_pairs(footprint, 0.0) for footprint in footprints])
            if footprints else np.zeros((0, 3)),
            color=_rgba(FOOTPRINT_COLOR, 0.35), width=1.0, antialias=True,
        )

        if self.terrain_input.isChecked():
            left, min_y, right, max_y = wide
            mx, my = projection.to_mercator(
                np.array([left, right]), np.array([max_y, min_y])
            )
            self.terrain_wide.request(float(mx[0]), float(my[0]), float(mx[1]), float(my[1]))
            self.refresh_visible_terrain()
        self.update_terrain_texture()

    def refresh_visible_terrain(self) -> None:
        """Show crisp OSM cartography in the current *visible* 3D footprint.

        A full-region texture cannot scale to street-level detail without
        downloading thousands of tiles. The coarse background remains under
        this focused layer, which follows the user's camera after zoom/pan.
        """
        if not self.terrain_input.isChecked() or self.projection is None:
            return
        rectangle = self.wide_ground_rectangle()
        if rectangle is None or self.canvas.width() <= 0 or self.canvas.height() <= 0:
            return
        min_x, min_y, max_x, max_y = rectangle
        hits: list[tuple[float, float]] = []
        width = max(1, self.canvas.width())
        height = max(1, self.canvas.height())
        # Sample the screen instead of assuming a fixed geographic rectangle.
        # This automatically follows all mouse/trackpad pan and zoom actions.
        for fraction_y in (0.0, 0.25, 0.5, 0.75, 1.0):
            for fraction_x in (0.0, 0.25, 0.5, 0.75, 1.0):
                try:
                    origin, direction = self.canvas.ray(
                        QPointF(fraction_x * width, fraction_y * height)
                    )
                    point = ground_point(origin, direction, 0.0)
                except (RuntimeError, ValueError, ZeroDivisionError):
                    # GL camera matrices may not be available before first show.
                    point = None
                if point is not None and all(np.isfinite(value) for value in point):
                    hits.append((float(point[0]), float(point[1])))
        if len(hits) >= 4:
            xs = [point[0] for point in hits]
            ys = [point[1] for point in hits]
            # A little overlap prevents seams while the camera moves.
            margin_x = max((max(xs) - min(xs)) * 0.08, 1.0)
            margin_y = max((max(ys) - min(ys)) * 0.08, 1.0)
            left = max(min_x, min(xs) - margin_x)
            right = min(max_x, max(xs) + margin_x)
            bottom = max(min_y, min(ys) - margin_y)
            top = min(max_y, max(ys) + margin_y)
        else:
            left, bottom, right, top = rectangle
        if right <= left or top <= bottom:
            return
        mx, my = self.projection.to_mercator(
            np.array([left, right]), np.array([top, bottom])
        )
        self.terrain.request(float(mx[0]), float(my[0]), float(mx[1]), float(my[1]))

    def update_terrain_texture(self) -> None:
        for tiles, item in self.terrain_layers:
            self.update_terrain_layer(tiles, item)
        self.canvas.update()

    def update_terrain_layer(self, tiles: _TerrainTiles, item) -> None:
        bounds = tiles.mercator_bounds()
        image = tiles.image
        if (
            bounds is None or image is None or self.projection is None
            or not self.terrain_input.isChecked() or tiles.tiles_drawn == 0
        ):
            item.setVisible(False)
            return
        item.setVisible(True)
        if self.terrain_versions.get(id(tiles)) == tiles.version:
            return  # the texture already holds this image
        self.terrain_versions[id(tiles)] = tiles.version
        width, height = image.width(), image.height()
        pixels = np.frombuffer(image.constBits(), dtype=np.ubyte).reshape(
            height, image.bytesPerLine()
        )[:, : width * 4].reshape(height, width, 4)
        # GLImageItem expects data[x, y] with y growing northwards (row 0 of the image is north).
        data = np.ascontiguousarray(pixels[::-1].transpose(1, 0, 2))
        left, top, right, bottom = bounds
        x0, y_north = self.projection.from_mercator(left, top)
        x1, y_south = self.projection.from_mercator(right, bottom)
        item.setData(data)
        item.resetTransform()
        item.scale((x1 - x0) / width, (y_north - y_south) / height, 1.0)
        item.translate(float(x0), float(y_south), 0.0)

    def update_level_plane(self) -> None:
        rectangle = self.ground_rectangle()
        visible = self.level_plane_input.isChecked() and rectangle is not None
        self.level_plane_item.setVisible(visible)
        self.level_cut_item.setVisible(False)
        if not visible:
            return
        min_x, min_y, max_x, max_y = self.scene_bounds
        z = float(self.projection.z(self.state.flight_level))
        self.level_plane_item.setMeshData(
            vertexes=np.array(
                [[min_x, min_y, z], [max_x, min_y, z], [max_x, max_y, z], [min_x, max_y, z]],
                dtype=np.float32,
            ),
            faces=np.array([[0, 1, 2], [0, 2, 3]], dtype=np.uint32),
        )
        frame = _pairs(
            np.array(
                [[min_x, min_y, z], [max_x, min_y, z], [max_x, max_y, z],
                 [min_x, max_y, z], [min_x, min_y, z]]
            )
        )
        cuts = [frame]
        for sector in self.state.primary:
            geometry = self.geometry_cache.get(sector.name)
            if geometry is None:
                continue
            cut = geometry.footprint_at(self.state.flight_level)
            if cut is not None:
                cuts.append(outline_pairs(cut, z))
        pairs = np.concatenate(cuts)
        colors = np.tile(np.array(_rgba(LEVEL_PLANE_COLOR, 0.85), dtype=np.float32), (len(pairs), 1))
        colors[: len(frame), 3] = 0.45
        _set_lines(self.level_cut_item, pairs, color=colors, width=1.6, antialias=True)

    def vertical_scale(self) -> float:
        return float(self.vertical_scale_input.value())

    def scale_item(self, item) -> None:
        item.resetTransform()
        item.scale(1.0, 1.0, self.vertical_scale())

    def update_scale(self) -> None:
        for item in self.scaled_items:
            self.scale_item(item)
        for items in self.sector_items.values():
            self.scale_item(items.mesh_item)
            self.scale_item(items.edge_item)

    def fit_camera(self, elevation: float, azimuth: float = -90.0) -> None:
        bounds = self.fitted_bounds or self.scene_bounds
        if bounds is None or self.projection is None:
            return
        min_x, min_y, max_x, max_y = bounds
        width = max(max_x - min_x, 1.0)
        depth = max(max_y - min_y, 1.0)
        aspect = max(self.canvas.width(), 1) / max(self.canvas.height(), 1)
        fov = radians(self.canvas.opts["fov"])
        # The field of view is horizontal: fit the width, and the depth through the aspect ratio.
        distance = max(width, depth * aspect * 0.75) / (2 * tan(fov / 2)) * 1.3
        z_middle = float(self.projection.z(self.max_level)) * self.vertical_scale() * 0.3
        self.canvas.setCameraPosition(
            pos=QVector3D((min_x + max_x) / 2, (min_y + max_y) / 2, z_middle),
            distance=distance,
            elevation=elevation,
            azimuth=azimuth,
        )
        if self.reserved_right_px:
            self._keep_3d_sectors_clear_of_card()
        # Base the min/max zoom on the *final* Fit, including space for the card.
        self.canvas.set_zoom_reference(float(self.canvas.opts["distance"]))
        self.terrain_camera_timer.start()

    def _sector_screen_bounds(self) -> tuple[float, float, float, float] | None:
        """Projected bounding box of primary-sector volumes in canvas pixels."""
        bounds = self.fitted_bounds or self.scene_bounds
        if bounds is None or self.projection is None:
            return None
        min_x, min_y, max_x, max_y = bounds
        # The sector meshes are vertically exaggerated by vertical_scale().
        z_top = float(self.projection.z(self.max_level)) * self.vertical_scale()
        matrix = view_projection(self.canvas)
        xs, ys = [], []
        for x in (min_x, max_x):
            for y in (min_y, max_y):
                for z in (0.0, z_top):
                    clip = matrix.map(QVector4D(x, y, z, 1.0))
                    if clip.w() <= 1e-6:
                        return None
                    xs.append((1.0 + clip.x() / clip.w()) * self.canvas.width() / 2)
                    ys.append((1.0 - clip.y() / clip.w()) * self.canvas.height() / 2)
        return min(xs), min(ys), max(xs), max(ys)

    def _keep_3d_sectors_clear_of_card(self) -> None:
        """Fill the unobstructed part of the 3D canvas without covering the card.

        A lateral pan alone leaves the sector footprints too small: the normal
        Fit is calculated for the *whole* canvas, but the card uses its right
        side. Instead fit the projected primary-sector volumes into the free
        rectangle, both zooming in when there is spare room and zooming out
        when needed. Camera-only changes preserve meshes and click targets.
        """
        canvas_width = self.canvas.width()
        canvas_height = self.canvas.height()
        reserved = min(self.reserved_right_px, max(0, canvas_width - 160))
        safe_width = canvas_width - reserved
        margin = 25.0  # leave sector labels clear of the card and edges
        fit_width = safe_width - 2.0 * margin
        fit_height = canvas_height - 2.0 * margin
        if fit_width <= 0 or fit_height <= 0:
            return

        target_x = safe_width / 2.0
        target_y = canvas_height / 2.0
        fov = radians(float(self.canvas.opts["fov"]))

        # The bounds are measured in the *actual* 3D camera projection, so
        # elevation, vertical exaggeration and perspective all count.
        for _ in range(12):
            box = self._sector_screen_bounds()
            if box is None:
                # Only needed if some of the projected 3D corners are behind
                # the camera (extreme zoom or a steep user-selected angle).
                self.canvas.setCameraPosition(
                    distance=float(self.canvas.opts["distance"]) * 1.45
                )
                continue

            left, top, right, bottom = box
            width = max(1.0, right - left)
            height = max(1.0, bottom - top)
            scale = max(width / fit_width, height / fit_height)

            # scale < 1 means the sector group is smaller than the available
            # space. Enlarge it; the previous algorithm only ever zoomed out.
            if scale < 0.965 or scale > 1.005:
                factor = min(1.6, max(0.72, scale * 1.025))
                self.canvas.setCameraPosition(
                    distance=float(self.canvas.opts["distance"]) * factor
                )

            # Shift to the centre of the *free* area, not the whole viewport.
            # Use the inverse view matrix so this also works at tilted angles.
            projected = self._sector_screen_bounds()
            if projected is None:
                continue
            x0, y0, x1, y1 = projected
            dx = (x0 + x1) / 2.0 - target_x
            dy = (y0 + y1) / 2.0 - target_y
            if abs(dx) > 1.0 or abs(dy) > 1.0:
                inverse, valid = self.canvas.viewMatrix().inverted()
                if valid:
                    distance = float(self.canvas.opts["distance"])
                    world_per_pixel = 2.0 * distance * tan(fov / 2.0) / canvas_width
                    right_vector = inverse.mapVector(QVector3D(1, 0, 0)).normalized()
                    down_vector = inverse.mapVector(QVector3D(0, -1, 0)).normalized()
                    centre = self.canvas.opts["center"]
                    self.canvas.setCameraPosition(
                        pos=centre + (right_vector * dx + down_vector * dy) * world_per_pixel
                    )

            if 0.965 <= scale <= 1.005 and abs(dx) <= 1.0 and abs(dy) <= 1.0:
                break

        # Allow a final small zoom-out if perspective makes any corner poke
        # through the reserved rectangle after the centring adjustment.
        final_box = self._sector_screen_bounds()
        if final_box is not None:
            left, top, right, bottom = final_box
            if (left < margin - 1 or right > safe_width - margin + 1
                    or top < margin - 1 or bottom > canvas_height - margin + 1):
                overflow = max(
                    (right - left) / fit_width,
                    (bottom - top) / fit_height,
                    1.0,
                )
                if overflow > 1.0:
                    self.canvas.setCameraPosition(
                        distance=float(self.canvas.opts["distance"]) * overflow * 1.025
                    )

    # ------------------------------------------------------------------
    # Playback animation
    # ------------------------------------------------------------------
    def start_animation(self, origin: datetime, target: datetime) -> None:
        duration = max(ANIMATION_FRAME_MS, self.playback_interval_ms * ANIMATION_FILL)
        self.animation = (origin, target, duration)
        self.animation_clock.start()
        if not self.animation_timer.isActive():
            self.animation_timer.start()

    def stop_animation(self) -> None:
        """Finish at once: the traffic is drawn at the target (window start)."""
        self.animation_timer.stop()
        if self.animation is not None:
            self.state.traffic_time = self.animation[1]
            self.animation = None
            self.mark_dirty("traffic")

    def animation_step(self) -> None:
        if self.animation is None or not self.isVisible():
            self.stop_animation()
            return
        origin, target, duration = self.animation
        fraction = min(1.0, self.animation_clock.elapsed() / duration)
        self.state.traffic_time = origin + (target - origin) * fraction
        if fraction >= 1.0:
            self.animation_timer.stop()
            self.animation = None
        if self.projection is None:
            return
        self.update_traffic()
        if self.state.section is not None:
            self.update_section()
        self.update_status_text()
        self.canvas.update()

    # ------------------------------------------------------------------
    # Traffic
    # ------------------------------------------------------------------
    def traffic_index(self) -> TrafficIndex | None:
        if self.traffic is None and self.trajectories:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                self.traffic = TrafficIndex(self.trajectories)
            finally:
                QApplication.restoreOverrideCursor()
        return self.traffic

    def section_points(self, path: np.ndarray) -> np.ndarray:
        """(longitude, latitude, FL) rows -> (scene x, scene y, FL) rows."""
        x, y = self.projection.xy(path[:, 0], path[:, 1])
        return np.column_stack((x, y, path[:, 2]))

    def scene_points(self, longitude, latitude, flight_level) -> np.ndarray:
        x, y = self.projection.xy(longitude, latitude)
        return np.column_stack((x, y, self.projection.z(flight_level))).astype(np.float32)

    def update_traffic(self) -> None:
        self.traffic_count = 0
        moment = self.state.traffic_time
        if moment is None and self.state.window is not None:
            moment = self.state.traffic_time = self.state.window[0]
        self.section_traffic = None
        self.section_trails = np.zeros((0, 3))
        if not self.traffic_input.isChecked() or moment is None:
            self.traffic_item.setVisible(False)
            self.trail_item.setVisible(False)
            return
        traffic = self.traffic_index()
        rectangle = self.wide_ground_rectangle()  # aircraft over the whole visible map
        if traffic is None or rectangle is None:
            self.traffic_item.setVisible(False)
            self.trail_item.setVisible(False)
            return
        min_x, min_y, max_x, max_y = rectangle

        def within(points: np.ndarray) -> np.ndarray:
            return (
                (points[:, 0] >= min_x) & (points[:, 0] <= max_x)
                & (points[:, 1] >= min_y) & (points[:, 1] <= max_y)
            )

        snapshot = traffic.positions_at(moment)
        points = self.scene_points(snapshot.longitude, snapshot.latitude, snapshot.flight_level)
        inside = within(points)
        self.traffic_count = int(inside.sum())
        # Aircraft of the flights entering the selected sector: bigger and in the sector colour.
        sector_flights = {entry.flight_identifier for entry in self.state.entries}
        highlighted = (
            np.isin(snapshot.flight_identifiers, list(sector_flights))
            if sector_flights and self.flights_input.isChecked()
            else np.zeros(len(points), dtype=bool)
        )
        colors = np.tile(_rgba(TRAFFIC_COLOR, 0.85), (len(points), 1)).astype(np.float32)
        colors[highlighted] = _rgba(FLIGHT_INSIDE_COLOR, 1.0)
        sizes = np.where(highlighted, 8.0, 4.5).astype(np.float32)
        self.section_traffic = (points[:, 0], points[:, 1], snapshot.flight_level, highlighted)
        _set_points(
            self.traffic_item, points[inside], color=colors[inside], size=sizes[inside]
        )

        if self.trails_input.isChecked():
            pairs = traffic.trails_at(moment, TRAIL_SECONDS)
            if len(pairs):
                trail_x, trail_y = self.projection.xy(pairs[:, 0], pairs[:, 1])
                self.section_trails = np.column_stack((trail_x, trail_y, pairs[:, 2]))
            pairs = self.scene_points(pairs[:, 0], pairs[:, 1], pairs[:, 2]) if len(pairs) else pairs
            if len(pairs):
                keep = within(pairs[1::2])  # by the newer end of each pair
                pairs = pairs.reshape(-1, 2, 3)[keep].reshape(-1, 3)
            _set_lines(
                self.trail_item, pairs, color=_rgba(TRAIL_COLOR, 0.55), width=1.2, antialias=True
            )
        else:
            self.trail_item.setVisible(False)

    def update_flights(self) -> None:
        self.flight_count = 0
        self.section_paths = []
        self.section_markers = []
        entries = self.state.entries if self.state.selected else []
        if not self.flights_input.isChecked() or not entries:
            for item in (self.path_item, self.inside_item, self.marker_item):
                item.setVisible(False)
            return
        traffic = self.traffic_index()
        if traffic is None:
            return
        outside_pairs, inside_pairs, markers, marker_colors = [], [], [], []
        for entry in entries:
            path = traffic.path(
                entry.flight_identifier, entry.entry_time - TRAFFIC_LEAD, entry.exit_time + TRAFFIC_LEAD
            )
            inside = traffic.path(entry.flight_identifier, entry.entry_time, entry.exit_time)
            if len(path):
                outside_pairs.append(_pairs(self.scene_points(path[:, 0], path[:, 1], path[:, 2])))
                self.section_paths.append((self.section_points(path), False))
            if len(inside):
                section_inside = self.section_points(inside)
                self.section_paths.append((section_inside, True))
                self.section_markers.append((section_inside[0], ENTRY_COLOR))
                self.section_markers.append((section_inside[-1], EXIT_COLOR))
                inside_pairs.append(
                    _pairs(self.scene_points(inside[:, 0], inside[:, 1], inside[:, 2]))
                )
                markers.append(self.scene_points(*inside[0])[0])
                marker_colors.append(_rgba(ENTRY_COLOR))
                markers.append(self.scene_points(*inside[-1])[0])
                marker_colors.append(_rgba(EXIT_COLOR))
                self.flight_count += 1
        empty = np.zeros((0, 3))
        _set_lines(
            self.path_item, np.concatenate(outside_pairs) if outside_pairs else empty,
            color=_rgba(FLIGHT_PATH_COLOR, 0.7), width=1.3, antialias=True,
        )
        _set_lines(
            self.inside_item, np.concatenate(inside_pairs) if inside_pairs else empty,
            color=_rgba(FLIGHT_INSIDE_COLOR, 1.0), width=2.6, antialias=True,
        )
        _set_points(
            self.marker_item, np.array(markers) if markers else empty,
            color=np.array(marker_colors, dtype=np.float32) if marker_colors else None, size=8.0,
        )

    def update_status_text(self) -> None:
        if self.section_button.isChecked():
            # Drawing a section: the instructions replace the navigation hint, in orange.
            self.footer_hint.setText(
                "Section: click point A on the ground  (press Section again to cancel)"
                if self.state.section_start is None
                else "Section: click point B on the ground  (press Section again to cancel)"
            )
            self.footer_hint.setStyleSheet(styles.SECTION_FOOTER_HINT_QSS)
            self.footer_hint.show()
        else:
            self.footer_hint.clear()
            self.footer_hint.hide()
            self.footer_hint.setStyleSheet("")

    # ------------------------------------------------------------------
    # Vertical section
    # ------------------------------------------------------------------
    def section_mode_toggled(self, checked: bool) -> None:
        """Section button: while checked, the next two clicks on the ground are A and B."""
        self.state.section_start = None
        if checked:
            self.canvas.setCursor(Qt.CursorShape.CrossCursor)
        else:
            self.canvas.unsetCursor()
        self.draw_section_line()
        self.update_status_text()

    def section_click(self, position: QPointF) -> None:
        point = self.ground_hit(position)
        if point is None:
            return
        if self.state.section_start is None:
            self.state.section_start = point
            self.draw_section_line(point)
            self.update_status_text()
            return
        (ax, ay), (bx, by) = self.state.section_start, point
        if np.hypot(bx - ax, by - ay) < 1.0:
            return  # same point twice: wait for a real B
        self.state.section = SectionLine(ax, ay, bx, by)
        self.state.section_start = None
        self.section_cache.clear()
        self.section_button.blockSignals(True)
        self.section_button.setChecked(False)
        self.section_button.blockSignals(False)
        self.canvas.unsetCursor()
        if self.section_window is not None:
            self.section_window.raise_()
        elif self.section_view.isHidden():
            self.section_view.show()
            total = max(1, self.splitter.height())
            self.splitter.setSizes([int(total * 0.5), total - int(total * 0.5)])
        self.draw_section_line()
        self.mark_dirty("section", "labels")

    def set_section_expanded(self, expanded: bool) -> None:
        """Expand: the section uses the whole map area (the 3D scene is hidden meanwhile)."""
        self.canvas.setVisible(not expanded)
        if not expanded:
            total = max(1, self.splitter.height())
            self.splitter.setSizes([int(total * 0.5), total - int(total * 0.5)])

    def set_section_window(self, detached: bool) -> None:
        """Window: move the section panel to its own resizable window and back."""
        view = self.section_view
        if detached and self.section_window is None:
            view.set_button_checked(view.expand_button, False)
            view.expand_button.setEnabled(False)
            self.canvas.setVisible(True)
            window = SectionWindow(self)
            window.closed.connect(lambda: self.set_section_window(False))
            window.layout().addWidget(view)  # reparents the panel out of the splitter
            view.show()
            self.section_window = window
            window.show()
            window.raise_()
        elif not detached and self.section_window is not None:
            window, self.section_window = self.section_window, None
            self.splitter.addWidget(view)
            view.set_button_checked(view.window_button, False)
            view.expand_button.setEnabled(True)
            view.setVisible(self.state.section is not None)
            window.closed.disconnect()
            window.close()
            window.deleteLater()
            if self.state.section is not None:
                total = max(1, self.splitter.height())
                self.splitter.setSizes([int(total * 0.5), total - int(total * 0.5)])

    def clear_section(self) -> None:
        self.state.section = None
        self.state.section_start = None
        self.section_cache.clear()
        if hasattr(self, "section_view"):
            self.set_section_window(False)
            self.section_view.set_button_checked(self.section_view.expand_button, False)
            self.canvas.setVisible(True)
        if hasattr(self, "section_button"):
            self.section_button.setChecked(False)
        if hasattr(self, "section_view"):
            self.section_view.hide()
        if hasattr(self, "section_line_item"):
            self.draw_section_line()
            self.mark_dirty("labels")

    def ground_hit(self, position: QPointF) -> tuple[float, float] | None:
        if self.projection is None:
            return None
        origin, direction = self.canvas.ray(position)
        return ground_point(origin, direction, 0.0)

    def draw_section_line(self, hover: tuple[float, float] | None = None) -> None:
        """Line A-B on the ground and the vertical curtain above it (or the line being drawn)."""
        line = self.state.section
        start = self.state.section_start
        if line is None and start is not None and hover is not None:
            line = SectionLine(start[0], start[1], hover[0], hover[1])
        if line is None or line.length <= 0:
            self.section_line_item.setVisible(False)
            self.section_curtain_item.setVisible(False)
            if start is not None:
                # Only A so far: a small cross on the ground.
                x, y = start
                size = 4.0
                _set_lines(
                    self.section_line_item,
                    np.array([[x - size, y, 0], [x + size, y, 0], [x, y - size, 0], [x, y + size, 0]],
                             dtype=np.float32),
                    color=_rgba(SECTION_COLOR), width=3.0, antialias=True,
                )
            self.canvas.update()
            return
        top = float(self.projection.z(max(self.max_level, 100.0)))
        a = (line.ax, line.ay)
        b = (line.bx, line.by)
        _set_lines(
            self.section_line_item,
            np.array([[*a, 0], [*b, 0], [*a, 0], [*a, top], [*b, 0], [*b, top], [*a, top], [*b, top]],
                     dtype=np.float32),
            color=_rgba(SECTION_COLOR), width=2.6, antialias=True,
        )
        self.section_curtain_item.setMeshData(
            vertexes=np.array([[*a, 0], [*b, 0], [*b, top], [*a, top]], dtype=np.float32),
            faces=np.array([[0, 1, 2], [0, 2, 3]], dtype=np.uint32),
        )
        self.section_curtain_item.setVisible(True)
        self.canvas.update()

    def section_sector_rectangles(self, name: str, geometry: _SectorGeometry, line: SectionLine) -> list:
        cached = self.section_cache.get(name)
        if cached is not None and cached[0] is geometry:
            return cached[1]
        rectangles = section_rectangles(
            line,
            [
                (layer.footprint, layer.bottom_level, display_top(layer.bottom_level, layer.top_level))
                for layer in geometry.layers
            ],
        )
        self.section_cache[name] = (geometry, rectangles)
        return rectangles

    def update_section(self) -> None:
        line = self.state.section
        if line is None or self.projection is None:
            return
        self.draw_section_line()
        corridor = self.section_view.corridor()
        primary = {sector.name for sector in self.state.primary}
        data = SectionData(
            length=line.length,
            corridor=corridor,
            flight_level=self.state.flight_level,
            level_color=LEVEL_PLANE_COLOR,
            aircraft_color=TRAFFIC_COLOR,
            highlight_color=FLIGHT_INSIDE_COLOR,
            trail_color=TRAIL_COLOR,
            path_color=FLIGHT_PATH_COLOR,
        )
        if self.state.overlays_visible:
            for name, items in self.sector_items.items():
                style = self.style_for(name)
                geometry = items.geometry
                levels = f"{level_text(geometry.bottom_level)} – {level_text(geometry.top_level)}"
                for d0, d1, bottom, top in self.section_sector_rectangles(name, geometry, line):
                    data.sectors.append(
                        SectionSector(
                            name=name, d0=d0, d1=d1, bottom=bottom, top=top,
                            fill=style.fill, fill_alpha=style.fill_alpha, edge=style.edge,
                            text=style.text, primary=name in primary,
                            selected=name == self.state.selected, level_text=levels,
                        )
                    )
        if self.section_traffic is not None:
            x, y, levels, highlighted = self.section_traffic
            distance, offset = line.project(x, y)
            inside = (np.abs(offset) <= corridor) & (distance >= 0) & (distance <= line.length)
            data.aircraft = np.column_stack((distance[inside], np.asarray(levels)[inside]))
            data.aircraft_highlighted = np.asarray(highlighted)[inside]
            data.trails = line.clip_pairs(self.section_trails, corridor)
        if self.flights_input.isChecked():
            outside = [line.clip_pairs(_pairs(points), corridor) for points, inner in self.section_paths if not inner]
            inner = [line.clip_pairs(_pairs(points), corridor) for points, inner in self.section_paths if inner]
            data.paths = np.concatenate(outside) if outside else np.zeros((0, 2))
            data.inside_paths = np.concatenate(inner) if inner else np.zeros((0, 2))
            for point, color in self.section_markers:
                distance, offset = line.project(point[0], point[1])
                if abs(float(offset)) <= corridor and 0 <= float(distance) <= line.length:
                    data.markers.append((float(distance), float(point[2]), color))
        if self.state.traffic_time is not None:
            data.time_text = f"{self.state.traffic_time:%H:%M}"
        self.section_view.set_data(data)

    # ------------------------------------------------------------------
    # Picking
    # ------------------------------------------------------------------
    def pick(self, position: QPointF) -> tuple[str, bool] | None:
        if not self.sector_items or not self.state.overlays_visible:
            return None
        origin, direction = self.canvas.ray(position)
        # Volumes live in unscaled heights: undo the vertical exaggeration on the ray.
        scale = self.vertical_scale()
        origin = origin / np.array([1.0, 1.0, scale])
        direction = direction / np.array([1.0, 1.0, scale])
        primary = {sector.name for sector in self.state.primary}
        volumes = [
            volume
            for items in self.sector_items.values()
            for volume in items.geometry.pick_volumes
        ]
        # Coloured sectors (the ones in the table) win over grey context sectors.
        hit = pick_volume(origin, direction, [v for v in volumes if v.sector_name in primary])
        if hit is not None:
            return hit[0].sector_name, True
        hit = pick_volume(origin, direction, [v for v in volumes if v.sector_name not in primary])
        return (hit[0].sector_name, False) if hit is not None else None

    def canvas_clicked(self, position: QPointF) -> None:
        if self.section_button.isChecked():
            self.section_click(position)
            return
        hit = self.pick(position)
        if hit is not None and hit[1]:
            self.sector_clicked.emit(hit[0])

    def canvas_hovered(self, position: QPointF) -> None:
        if self.section_button.isChecked():
            # Rubber band from A to the mouse while the section is being drawn.
            if self.state.section_start is not None:
                hover = self.ground_hit(position)
                if hover is not None:
                    self.draw_section_line(hover)
            return
        self.hover_position = position
        self.hover_timer.start()

    def update_hover(self) -> None:
        position = self.hover_position
        if position is None:
            return
        hit = self.pick(position)
        if hit is None:
            QToolTip.hideText()
            self.canvas.unsetCursor()
            return
        name, primary = hit
        geometry = self.sector_items[name].geometry
        status = {
            "overloaded": "Overloaded",
            "warning": "80–100% capacity",
        }.get(self.state.statuses.get(name), "Active")
        lines = [
            f"<b>{name}</b>",
            f"{level_text(geometry.bottom_level)} – {level_text(geometry.top_level)}",
            status if primary else f"Not at FL{self.state.flight_level}",
        ]
        QToolTip.showText(self.canvas.mapToGlobal(position.toPoint()), "<br>".join(lines), self.canvas)
        if primary:
            self.canvas.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.canvas.unsetCursor()
