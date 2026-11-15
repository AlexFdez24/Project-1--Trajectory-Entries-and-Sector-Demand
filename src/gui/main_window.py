from src.gui import styles
from bisect import bisect_left, bisect_right
from collections import Counter, OrderedDict
from datetime import datetime, timedelta
from math import atan, ceil, exp, floor, log, log2, pi, radians, tan
from pathlib import Path
from PySide6.QtCore import QThread, QLocale
from PySide6.QtCore import QDate, QEvent, QPoint, QPointF, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QInputDevice, QPainter, QPalette, QPen, QPainterPath, QPixmap, QPolygonF, QTransform
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkProxy, QNetworkReply
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QButtonGroup,
    QCalendarWidget,
    QComboBox,
    QDateEdit,
    QDialog,
    QFileDialog,
    QFrame,
    QGraphicsItem,
    QGraphicsPolygonItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListView,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QStyle,
    QStyleFactory,
    QProxyStyle,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from shapely.ops import polylabel, unary_union
from src.services.airspace_builder import build_airspace
from src.services.demand_calculator import EntryWindowIndex, scaled_capacity
from src.services.analysis_features import (
    classify_exit_reason, configuration_changes, find_daily_hotspots,
    position_at, relevant_segments,
    segment_endpoints,
)
from .map_switcher import SectorMapSwitcher
from .osm_basemap import (
    OSM_ATTRIBUTION, OSM_ATTRIBUTION_STYLE,
    enable_osm_disk_cache, osm_tile_request,
)
from .gui_analysis import (
    ConfigurationTimeline, FlightInspectorDialog, HotspotExplorerDialog,
)
from src.services.entry_exporter import export_entries_csv
from src.services.demand_exporter import (
    collect_overview_demand_rows, daily_sample_times, export_overview_demand_csv,
)
from src.services.trajectory_entry_detector import detect_entries
from src.parsers.accs_parser import parse_accs
from src.parsers.are_parser import parse_are
from src.parsers.cfg_parser import parse_cfg
from src.parsers.cos_parser import parse_cos
from src.parsers.csv_parser import read_capacities_from_csv
from src.parsers.sls_parser import parse_sls
from src.parsers.so6_parser import parse_so6
from src.parsers.spc_parser import parse_spc
FILE_TYPES = {
    "ARE": ("Airblocks", "*.are", True),
    "SLS": ("Elementary sectors", "*.sls", True),
    "SPC": ("Collapsed sectors", "*.spc", True),
    "CFG": ("Configurations", "*.cfg", True),
    "COS": ("Opening scheme", "*.cos", True),
    "SO6": ("Trajectories", "*.so6", True),
    "CAPACITY": ("Sector capacities", "*.csv", True),
    "ACCS": ("ACC filter", "*.txt", True),
}
DEFAULT_FILES = {
    "ARE": "sectors_1608.are",
    "SLS": "sectors_1608.sls",
    "SPC": "Airspace_1608.spc",
    "CFG": "Configuration_1608.cfg",
    "COS": "OpeningScheme_1608.cos",
    "SO6": "20160728Initial_initial.so6",
    "CAPACITY": "capacity_sector_level.csv",
    "ACCS": "accs.txt",
}

# ==============================================================================================
# Class: TriangleArrowStyle
# Description: Paint compact, visible triangular indicators for spin boxes.
# ==============================================================================================
class TriangleArrowStyle(QProxyStyle):
    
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

# ==============================================================================================
# Class: NoCaretLineEditStyle
# Description: Hide the text insertion caret while keeping QLineEdit fully editable.
# ==============================================================================================
class NoCaretLineEditStyle(QProxyStyle):

    def pixelMetric(self, metric, option=None, widget=None):
        if metric == QStyle.PixelMetric.PM_TextCursorWidth:
            return 0
        return super().pixelMetric(metric, option, widget)

# ==============================================================================================
# Class: NoCaretLineEdit
# Description: Editable line edit that suppresses the caret without painting over text.
# ==============================================================================================
class NoCaretLineEdit(QLineEdit):
    
    def paintEvent(self, event) -> None:
        
        was_read_only = self.isReadOnly()
        if not was_read_only:
            self.setReadOnly(True)
        try:
            super().paintEvent(event)
        finally:
            if not was_read_only:
                self.setReadOnly(False)

# ==============================================================================================
# Class: CleanSpinBox
# Description: Editable numeric selector without a visible caret or blue arrow selection.
# ==============================================================================================
class CleanSpinBox(QSpinBox):
    
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setLineEdit(NoCaretLineEdit(self))
        editor = self.lineEdit()
        if editor is not None:
            palette = editor.palette()
            palette.setColor(QPalette.ColorRole.Highlight, QColor("#ffffff"))
            palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#111111"))
            editor.setPalette(palette)
        self.editingFinished.connect(self._clear_arrow_focus)

    def stepBy(self, steps: int) -> None:
        super().stepBy(steps)
        self._clear_arrow_focus()
        QTimer.singleShot(0, self._clear_arrow_focus)

    def _clear_arrow_focus(self) -> None:
        editor = self.lineEdit()
        if editor is not None:
            editor.deselect()

# ==============================================================================================
# Class: EntryDetailsSelectionDelegate
# Description: Show selected entry rows in bold black without a selection highlight.
# ==============================================================================================
class EntryDetailsSelectionDelegate(QStyledItemDelegate):
    
    def paint(self, painter, option, index) -> None:
        option = option.__class__(option)
        if option.state & QStyle.StateFlag.State_Selected:
            option.state &= ~QStyle.StateFlag.State_HasFocus
            option.palette.setColor(QPalette.ColorRole.Highlight, QColor("#e8eef8"))
            option.palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#111111"))
            font = QFont(option.font)
            font.setBold(True)
            option.font = font
        super().paint(painter, option, index)

# ==============================================================================================
# Class: StatusColourSelectionDelegate
# Description: Keep each item's foreground colour when its table row is selected.
# ==============================================================================================
class StatusColourSelectionDelegate(QStyledItemDelegate):
    
    def paint(self, painter, option, index) -> None:
        option = option.__class__(option)
        if option.state & QStyle.StateFlag.State_Selected:
            option.state &= ~QStyle.StateFlag.State_HasFocus
            foreground = index.data(Qt.ItemDataRole.ForegroundRole)
            if foreground is not None:
                option.palette.setBrush(
                    QPalette.ColorRole.HighlightedText, QBrush(foreground)
                )
            else:
                option.palette.setBrush(
                    QPalette.ColorRole.HighlightedText,
                    option.palette.brush(QPalette.ColorRole.Text),
                )
        super().paint(painter, option, index)

# ==============================================================================================
# Function: centered_table_item
# Description: Make all data cells consistent in Overview and Entry details.
#
# Inputs:
#   value                 : Input value [str].
#
# Outputs:
#   return                : QTableWidgetItem.
# ==============================================================================================
def centered_table_item(value: str) -> QTableWidgetItem:
    item = QTableWidgetItem(value)
    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    return item

# ==============================================================================================
# Function: format_capacity
# Description: Show no more than one decimal, without a redundant trailing zero.
#
# Inputs:
#   value                 : Input value [float | None].
#
# Outputs:
#   return                : str.
# ==============================================================================================
def format_capacity(value: float | None) -> str:
    return "-" if value is None else f"{value:.1f}".rstrip("0").rstrip(".")

# ==============================================================================================
# Class: EntriesThread
# Description: Defines the entries thread and groups its related data and behaviour.
#
# Attributes:
#   trajectories            : Data used by the class.
#   airspace                : Data used by the class.
#   minimum_time_seconds    : Data used by the class.
#   reentry_time_seconds    : Data used by the class.
#   result                  : Data used by the class.
#   error_message           : Data used by the class.
# ==============================================================================================
class EntriesThread(QThread):
    progress = Signal(int)

    def __init__(
        self, trajectories, airspace,
        minimum_time_seconds: int, reentry_time_seconds: int, parent=None,
    ) -> None:
        super().__init__(parent)
        self.trajectories = trajectories
        self.airspace = airspace
        self.minimum_time_seconds = minimum_time_seconds
        self.reentry_time_seconds = reentry_time_seconds
        self.result: list | None = None
        self.error_message: str | None = None

    @property
    def parameters(self) -> tuple[int, int]:
        return self.minimum_time_seconds, self.reentry_time_seconds

    def run(self) -> None:
        try:
            self.result = detect_entries(
                self.trajectories,
                self.airspace,
                minimum_time_seconds=self.minimum_time_seconds,
                reentry_time_seconds=self.reentry_time_seconds,
                progress_callback=self.progress.emit,
            )
        except Exception as error:
            self.error_message = str(error)

# ==============================================================================================
# Class: SectorPolygonItem
# Description: Defines the sector polygon item and groups its related data and behaviour.
#
# Attributes:
#   sector_name             : Data used by the class.
#   callback                : Data used by the class.
# ==============================================================================================
class SectorPolygonItem(QGraphicsPolygonItem):

    def __init__(self, sector_name: str, polygon: QPolygonF, callback) -> None:
        super().__init__(polygon)
        self.sector_name = sector_name
        self.callback = callback
        self.setAcceptHoverEvents(True)
    
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.callback(self.sector_name)
            event.accept()
            return
        super().mousePressEvent(event)

# ==============================================================================================
# Class: SectorMapView
# Description: Defines the sector map view and groups its related data and behaviour.
#
# Attributes:
#   map_scene               : Data used by the class.
#   _pan_origin             : Data used by the class.
#   _pan_previous           : Data used by the class.
#   _pan_dragging           : Data used by the class.
#   _is_shutting_down       : Data used by the class.
#   _tile_refresh_timer     : Data used by the class.
#   empty_level_label       : Data used by the class.
#   osm_attribution         : Data used by the class.
#   track_items             : Data used by the class.
#   inspector_mode          : Data used by the class.
#   sector_items            : Data used by the class.
#   sector_labels           : Data used by the class.
#   label_positions         : Data used by the class.
#   selected_sector         : Data used by the class.
#   sector_statuses         : Data used by the class.
#   overlays_visible        : Data used by the class.
#   map_rect                : Data used by the class.
#   zoom_level              : Data used by the class.
#   reserved_right_px       : Data used by the class.
#   last_click_scene_pos    : Data used by the class.
#   tile_cache              : Data used by the class.
#   tile_items              : Data used by the class.
#   pending_tiles           : Data used by the class.
#   visible_tile_keys       : Data used by the class.
#   active_tile_zoom        : Data used by the class.
#   tile_queue              : Data used by the class.
#   network                 : Data used by the class.
# ==============================================================================================
class SectorMapView(QGraphicsView):
    sector_clicked = Signal(str)
    view_changed = Signal()
    TILE_SIZE = 256
    TILE_ZOOM = 6
    MIN_TILE_ZOOM = 2
    MAX_TILE_ZOOM = 17
    MAX_VISIBLE_TILES = 144
    MAX_TILE_REQUESTS = 8
    MAX_MEMORY_TILES = 280
    
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.map_scene = QGraphicsScene(self)
        self.setScene(self.map_scene)
        world_size = self.TILE_SIZE * (2 ** self.TILE_ZOOM)
        self.map_scene.setSceneRect(QRectF(0, 0, world_size, world_size))
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
        self._pan_origin: QPoint | None = None
        self._pan_previous: QPoint | None = None
        self._pan_dragging = False
        self._is_shutting_down = False
        self._tile_refresh_timer = QTimer(self)
        self._tile_refresh_timer.setSingleShot(True)
        self._tile_refresh_timer.setInterval(55)
        self._tile_refresh_timer.timeout.connect(self.load_visible_tiles)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setBackgroundBrush(QBrush(QColor("#b8c8b0")))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.empty_level_label = QLabel(self.viewport())
        self.empty_level_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_level_label.setStyleSheet(
            styles.EMPTY_FL_LABEL_QSS
        )
        self.empty_level_label.hide()
        self.empty_level_label.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
        )
        self.osm_attribution = QLabel(OSM_ATTRIBUTION, self.viewport())
        self.osm_attribution.setOpenExternalLinks(True)
        self.osm_attribution.setStyleSheet(OSM_ATTRIBUTION_STYLE)
        self.osm_attribution.adjustSize()
        self.position_osm_attribution()
        self.track_items: list[QGraphicsItem] = []
        self.inspector_mode = False
        self.sector_items: dict[str, list[QGraphicsPolygonItem]] = {}
        self.sector_labels: dict[str, QGraphicsSimpleTextItem] = {}
        self.label_positions: dict[str, QPointF] = {}
        self.selected_sector: str | None = None
        self.sector_statuses: dict[str, str] = {}
        self.overlays_visible = True
        self.map_rect = QRectF()
        self.zoom_level = 0
        self.reserved_right_px = 0
        self.last_click_scene_pos: QPointF | None = None
        self.tile_cache: OrderedDict[tuple[int, int, int], QPixmap] = OrderedDict()
        self.tile_items: dict[tuple[int, int, int], QGraphicsItem] = {}
        self.pending_tiles: dict[QNetworkReply, tuple[int, int, int]] = {}
        self.visible_tile_keys: set[tuple[int, int, int]] = set()
        self.active_tile_zoom: int | None = None
        self.tile_queue: list[tuple[int, int, int]] = []
        self.network = QNetworkAccessManager(self)
        enable_osm_disk_cache(self.network, "2d")
        self.network.setProxy(
            QNetworkProxy(QNetworkProxy.ProxyType.NoProxy)
        )
        self.horizontalScrollBar().valueChanged.connect(
            lambda _: self.viewport_changed()
        )
        self.verticalScrollBar().valueChanged.connect(
            lambda _: self.viewport_changed()
        )

    def position_osm_attribution(self) -> None:
        label = self.osm_attribution
        right = 8 + getattr(self, "reserved_right_px", 0)
        label.move(max(5, self.viewport().width() - label.width() - right),
                   max(5, self.viewport().height() - label.height() - 8))
        label.raise_()

    def viewport_changed(self) -> None:
        if self._is_shutting_down:
            return
        self._tile_refresh_timer.start()
        self.center_empty_level_message()
        self.view_changed.emit()

    def center_empty_level_message(self) -> None:
        if not hasattr(self, "empty_level_label") or self.empty_level_label.isHidden():
            return
        self.empty_level_label.adjustSize()
        x = (self.viewport().width() - self.empty_level_label.width()) // 2
        y = (self.viewport().height() - self.empty_level_label.height()) // 2
        self.empty_level_label.move(max(0, x), max(0, y))
        self.empty_level_label.raise_()

    def _pan_by_pixels(self, dx: int, dy: int) -> None:
        if dx:
            bar = self.horizontalScrollBar()
            bar.setValue(bar.value() - int(dx))
        if dy:
            bar = self.verticalScrollBar()
            bar.setValue(bar.value() - int(dy))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            point = event.position().toPoint()
            self._pan_origin = self._pan_previous = point
            self._pan_dragging = False
            self.last_click_scene_pos = self.mapToScene(point)
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._pan_origin is not None and event.buttons() & Qt.MouseButton.LeftButton:
            point = event.position().toPoint()
            if not self._pan_dragging:
                threshold = QApplication.startDragDistance()
                if (point - self._pan_origin).manhattanLength() < threshold:
                    event.accept()
                    return
                self._pan_dragging = True
            delta = point - self._pan_previous
            self._pan_previous = point
            self._pan_by_pixels(delta.x(), delta.y())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._pan_origin is not None:
            was_dragging = self._pan_dragging
            self._pan_origin = self._pan_previous = None
            self._pan_dragging = False
            self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
            if not was_dragging and self.overlays_visible:
                for item in self.items(event.position().toPoint()):
                    if isinstance(item, SectorPolygonItem):
                        self.sector_clicked.emit(item.sector_name)
                        break
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _zoom_by_steps(self, steps: float, anchor: QPoint | None = None) -> None:
        target = max(-4.0, min(28.0, self.zoom_level + float(steps)))
        change = target - self.zoom_level
        if abs(change) < 1e-6:
            return
        self.zoom_level = target
        if anchor is None:
            anchor = self.viewport().rect().center()
        before = self.mapToScene(anchor)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        self.scale(1.18 ** change, 1.18 ** change)
        after = self.mapToScene(anchor)
        centre = self.mapToScene(self.viewport().rect().center())
        self.centerOn(centre + before - after)
        self.viewport_changed()

    def _handle_native_pinch(self, event) -> bool:
        if (event.type() != QEvent.Type.NativeGesture
                or event.gestureType() != Qt.NativeGestureType.ZoomNativeGesture):
            return False
        magnification = max(0.05, 1.0 + float(event.value()))
        self._zoom_by_steps(
            log(magnification) / log(1.18), event.position().toPoint()
        )
        event.accept()
        return True

    def viewportEvent(self, event) -> bool:
        if self._handle_native_pinch(event):
            return True
        return super().viewportEvent(event)

    def event(self, event) -> bool:
        if self._handle_native_pinch(event):
            return True
        return super().event(event)

    def coordinate_degrees(self, longitude: float, latitude: float) -> tuple[float, float]:
        lon = float(longitude) / 60.0
        lat = float(latitude) / 60.0
        return lon, max(-85.0511, min(85.0511, lat))

    def world_point(self, longitude: float, latitude: float) -> QPointF:
        lon, lat = self.coordinate_degrees(longitude, latitude)
        world_size = self.TILE_SIZE * (2 ** self.TILE_ZOOM)
        x = (lon + 180.0) / 360.0 * world_size
        lat_rad = radians(lat)
        y = (
            1.0
            - log(tan(lat_rad) + 1.0 / max(1e-12, __import__("math").cos(lat_rad))) / pi
        ) / 2.0 * world_size
        return QPointF(x, y)
    
    def polygon_geometries(self, geometry):
        if geometry is None or getattr(geometry, "is_empty", True):
            return []
        if getattr(geometry, "geom_type", "") == "Polygon":
            return [geometry]
        polygons = []
        for part in getattr(geometry, "geoms", []):
            polygons.extend(self.polygon_geometries(part))
        return polygons
    
    def geometry_at_level(self, sector, flight_level: int):
        polygons = []
        for volume in getattr(sector, "volumes", []):
            try:
                if volume.contains_level(flight_level):
                    polygons.append(volume.polygon)
            except Exception:
                continue
        if not polygons:
            return None
        try:
            return unary_union(polygons)
        except Exception:
            return None
    
    def label_anchor(self, geometry) -> QPointF:
        polygons = self.polygon_geometries(geometry)
        polygon = max(polygons, key=lambda item: item.area)
        try:
            point = polylabel(polygon, tolerance=0.5)
        except Exception:
            point = polygon.representative_point()
        return self.world_point(point.x, point.y)

    @staticmethod
    def center_label(label: QGraphicsSimpleTextItem) -> None:
        center = label.boundingRect().center()
        label.setTransform(QTransform.fromTranslate(-center.x(), -center.y()))

    def normal_pen(self) -> QPen:
        pen = QPen(QColor("#365b78"))
        pen.setWidthF(1.15)
        pen.setCosmetic(True)
        return pen
    
    def selected_pen(self, sector_name: str) -> QPen:
        status = getattr(self, "sector_statuses", {}).get(sector_name)
        if status == "overloaded":
            color = QColor("#b91c1c")
        elif status == "warning":
            color = QColor("#ea8a00")
        else:
            color = QColor("#2563eb")
        pen = QPen(color)
        pen.setWidthF(3.0)
        pen.setCosmetic(True)
        return pen
    
    def normal_brush(self) -> QBrush:
        color = QColor("#8db7d6")
        color.setAlpha(72)
        return QBrush(color)

    def selected_normal_brush(self) -> QBrush:
        color = QColor("#6fa9d2")
        color.setAlpha(235)
        return QBrush(color)

    def warning_brush(self) -> QBrush:
        color = QColor("#f59e0b")
        color.setAlpha(105)
        return QBrush(color)

    def selected_warning_brush(self) -> QBrush:
        color = QColor("#f59e0b")
        color.setAlpha(190)
        return QBrush(color)

    def overloaded_brush(self) -> QBrush:
        color = QColor("#dc2626")
        color.setAlpha(115)
        return QBrush(color)

    def selected_overloaded_brush(self) -> QBrush:
        color = QColor("#dc2626")
        color.setAlpha(200)
        return QBrush(color)

    def status_brush(self, sector_name: str, selected: bool = False) -> QBrush:
        status = getattr(self, "sector_statuses", {}).get(sector_name)
        if status == "overloaded":
            return (
                self.selected_overloaded_brush()
                if selected
                else self.overloaded_brush()
            )
        if status == "warning":
            return (
                self.selected_warning_brush()
                if selected
                else self.warning_brush()
            )
        return self.selected_normal_brush() if selected else self.normal_brush()

    def set_sector_statuses(self, statuses: dict[str, str]) -> None:
        self.sector_statuses = statuses
        for name, items in self.sector_items.items():
            for item in items:
                item.setPen(
                    self.selected_pen(name) if name == self.selected_sector else self.normal_pen()
                )
                item.setBrush(self.status_brush(name, selected=name == self.selected_sector))
    
    def set_sector_overlays_visible(self, visible: bool) -> None:
        self.overlays_visible = visible
        for items in self.sector_items.values():
            for item in items:
                item.setVisible(visible)
        for label in self.sector_labels.values():
            label.setVisible(visible)

    def reference_bounds(self, sectors, flight_level: int) -> list[tuple[float, float, float, float]]:
        bounds = []
        for sector in sectors:
            for volume in getattr(sector, "volumes", []):
                if not volume.contains_level(flight_level):
                    continue
                try:
                    min_lon, min_lat, max_lon, max_lat = volume.polygon.bounds
                    p1 = self.world_point(min_lon, min_lat)
                    p2 = self.world_point(max_lon, max_lat)
                    bounds.append((
                        min(p1.x(), p2.x()), min(p1.y(), p2.y()),
                        max(p1.x(), p2.x()), max(p1.y(), p2.y()),
                    ))
                except Exception:
                    continue
        return bounds

    def display_flight_path(self, trajectory, entry, exit_assessment=None) -> None:
        for item in self.track_items:
            self.map_scene.removeItem(item)
        self.track_items.clear()
        bounds = QRectF(self.map_rect) if self.sector_items else QRectF()
        for segment in relevant_segments(trajectory, entry):
            first, last = segment_endpoints(segment)
            start = self.world_point(first.longitude, first.latitude)
            finish = self.world_point(last.longitude, last.latitude)
            path = QPainterPath(start)
            path.lineTo(finish)
            if self.inspector_mode:
                halo_pen = QPen(QColor("#ffffff"), 6.5)
                halo_pen.setCosmetic(True)
                halo = self.map_scene.addPath(path, halo_pen)
                halo.setZValue(29)
                self.track_items.append(halo)
            route_pen = QPen(QColor("#155eef"), 3.5 if self.inspector_mode else 3)
            route_pen.setCosmetic(True)
            item = self.map_scene.addPath(path, route_pen)
            item.setZValue(30)
            item.setToolTip(
                f"SO6: {first.moment:%H:%M:%S} FL{first.flight_level:.0f} "
                f"→ {last.moment:%H:%M:%S} FL{last.flight_level:.0f}"
            )
            self.track_items.append(item)
            bounds = bounds.united(item.sceneBoundingRect())
        for when, name in (
            (entry.entry_time, "Entry"),
            (entry.exit_time, "End of stay"),
        ):
            point = position_at(trajectory, when)
            if point is None:
                continue
            position = self.world_point(point.longitude, point.latitude)
            is_end = name == "End of stay"
            kind = exit_assessment.kind if is_end and exit_assessment else "unconfirmed"
            if not is_end:
                colour = "#059669"
                shape = "circle"
            elif kind in {"sector_closed", "configuration_change"}:
                colour = "#d97706"
                shape = "square"
            elif kind in {"boundary_exit", "vertical_exit"}:
                colour = "#e36236"
                shape = "circle"
            else:
                colour = "#64748b"
                shape = "square"
            marker_size = 14.0
            marker_radius = marker_size / 2.0
            marker_pen = QPen(QColor("#ffffff"), 2)
            marker_pen.setCosmetic(True)
            if shape == "square":
                item = self.map_scene.addRect(
                    -marker_radius, -marker_radius, marker_size, marker_size,
                    marker_pen, QBrush(QColor(colour)),
                )
            else:
                item = self.map_scene.addEllipse(
                    -marker_radius, -marker_radius, marker_size, marker_size,
                    marker_pen, QBrush(QColor(colour)),
                )
            item.setPos(position)
            item.setFlag(
                QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True
            )
            item.setZValue(40)
            tooltip = f"{name}: {when:%H:%M:%S} · FL{point.flight_level:.0f}"
            if is_end and exit_assessment is not None:
                tooltip += f"\n{exit_assessment.label}\n{exit_assessment.description}"
            item.setToolTip(tooltip)
            self.track_items.append(item)
            bounds = bounds.united(item.sceneBoundingRect())
        if not bounds.isEmpty():
            self.map_rect = bounds.adjusted(-20, -20, 20, 20)
        self.fit_to_sectors()
        if self.inspector_mode:
            self.position_inspector_sector_label(trajectory, entry)

    def position_inspector_sector_label(self, trajectory, entry) -> None:
        label = self.sector_labels.get(entry.sector_name)
        polygons = self.sector_items.get(entry.sector_name, [])
        anchor = self.label_positions.get(entry.sector_name)
        if label is None or not polygons or anchor is None:
            return

        from math import hypot

        anchor_screen = self.mapFromScene(anchor)
        width = label.boundingRect().width()
        height = label.boundingRect().height()
        half_width = width / 2 + 6
        half_height = height / 2 + 5

        segments_screen = []
        for segment in relevant_segments(trajectory, entry):
            first, last = segment_endpoints(segment)
            a = self.mapFromScene(self.world_point(first.longitude, first.latitude))
            b = self.mapFromScene(self.world_point(last.longitude, last.latitude))
            segments_screen.append((float(a.x()), float(a.y()), float(b.x()), float(b.y())))

        markers = []
        for moment in (entry.entry_time, entry.exit_time):
            point = position_at(trajectory, moment)
            if point is not None:
                marker = self.mapFromScene(self.world_point(point.longitude, point.latitude))
                markers.append((float(marker.x()), float(marker.y())))

        def contained(x: float, y: float) -> bool:
            offsets = ((0, 0), (-half_width, -half_height),
                       (-half_width, half_height), (half_width, -half_height),
                       (half_width, half_height))
            for dx, dy in offsets:
                scene_point = self.mapToScene(QPoint(int(round(x + dx)), int(round(y + dy))))
                if not any(
                    item.polygon().containsPoint(
                        item.mapFromScene(scene_point), Qt.FillRule.OddEvenFill
                    ) for item in polygons
                ):
                    return False
            return True

        def segment_distance(x: float, y: float, a: float, b: float,
                             c: float, d: float) -> float:
            length_squared = (c - a) ** 2 + (d - b) ** 2
            if length_squared == 0:
                return hypot(x - a, y - b)
            fraction = max(0.0, min(1.0, ((x - a) * (c - a) + (y - b) * (d - b)) / length_squared))
            return hypot(x - (a + fraction * (c - a)), y - (b + fraction * (d - b)))

        cx, cy = float(anchor_screen.x()), float(anchor_screen.y())
        offsets = [
            (0, 0), (-40, -35), (40, -35), (-40, 35), (40, 35),
            (-70, -50), (70, -50), (-70, 50), (70, 50),
            (-70, 0), (70, 0), (0, -50), (0, 50),
            (-110, -45), (110, -45), (-110, 45), (110, 45),
        ]
        best = None
        for dx, dy in offsets:
            x, y = cx + dx, cy + dy
            if not contained(x, y):
                continue
            route_distance = min(
                (segment_distance(x, y, *segment) for segment in segments_screen),
                default=120.0,
            )
            marker_distance = min(
                (hypot(x - mx, y - my) for mx, my in markers),
                default=120.0,
            )
            clearance = min(route_distance - half_width, marker_distance - half_width - 9)
            score = clearance - 0.025 * hypot(dx, dy)
            if best is None or score > best[0]:
                best = (score, x, y)
        if best is not None:
            new_position = self.mapToScene(QPoint(int(round(best[1])), int(round(best[2]))))
            label.setPos(new_position)

    def set_sectors(self, sectors, flight_level: int, reference_sectors=None, no_sectors_on_day: bool = False) -> None:
        for item in self.track_items:
            self.map_scene.removeItem(item)
        self.track_items.clear()
        for items in self.sector_items.values():
            for item in items:
                self.map_scene.removeItem(item)
        for label in self.sector_labels.values():
            self.map_scene.removeItem(label)
        self.sector_items = {}
        self.sector_labels = {}
        self.label_positions = {}
        self.selected_sector = None
        self.sector_statuses = {}
        self.overlays_visible = True

        sector_geometries = []
        bounds = []
        for sector in sectors:
            geometry = (
                sector.footprint if self.inspector_mode
                else self.geometry_at_level(sector, flight_level)
            )
            if geometry is None or getattr(geometry, "is_empty", True):
                continue
            sector_geometries.append((sector, geometry))
            try:
                min_lon, min_lat, max_lon, max_lat = geometry.bounds
                p1 = self.world_point(min_lon, min_lat)
                p2 = self.world_point(max_lon, max_lat)
                bounds.append((
                    min(p1.x(), p2.x()), min(p1.y(), p2.y()),
                    max(p1.x(), p2.x()), max(p1.y(), p2.y()),
                ))
            except Exception:
                continue

        if not self.inspector_mode and no_sectors_on_day:
            self.empty_level_label.setText("No sectors available on this date")
            self.empty_level_label.adjustSize()
            self.empty_level_label.show()
            self.center_empty_level_message()
        elif not self.inspector_mode and not sector_geometries:
            self.empty_level_label.setText(
                f"No sectors available at FL{flight_level}"
            )
            self.empty_level_label.adjustSize()
            self.empty_level_label.show()
            self.center_empty_level_message()
        else:
            self.empty_level_label.hide()

        if not bounds and self.map_rect.isEmpty() and reference_sectors:
            bounds = self.reference_bounds(reference_sectors, flight_level)

        if bounds:
            min_x = min(value[0] for value in bounds)
            min_y = min(value[1] for value in bounds)
            max_x = max(value[2] for value in bounds)
            max_y = max(value[3] for value in bounds)
            width = max(max_x - min_x, 1.0)
            height = max(max_y - min_y, 1.0)
            padding = max(width, height) * 0.08
            self.map_rect = QRectF(
                min_x - padding,
                min_y - padding,
                width + 2 * padding,
                height + 2 * padding,
            )
        elif self.map_rect.isEmpty():
            self.map_rect = self.europe_rect()

        label_candidates = []
        for sector, geometry in sector_geometries:
            for polygon in self.polygon_geometries(geometry):
                points = [
                    self.world_point(coord[0], coord[1])
                    for coord in polygon.exterior.coords
                ]
                if len(points) < 3:
                    continue
                item = SectorPolygonItem(
                    sector.name,
                    QPolygonF(points),
                    self.sector_clicked.emit,
                )
                item.setPen(self.normal_pen())
                item.setBrush(self.status_brush(sector.name))
                item.setZValue(10)
                self.map_scene.addItem(item)
                self.sector_items.setdefault(sector.name, []).append(item)
            try:
                position = self.label_anchor(geometry)
                self.label_positions[sector.name] = position
                label_candidates.append((float(geometry.area), sector.name, position))
            except Exception:
                pass
        label_candidates.sort(reverse=True)
        label_limit = 42 if len(label_candidates) <= 55 else 30
        for _, sector_name, position in label_candidates[:label_limit]:
            label = QGraphicsSimpleTextItem(sector_name)
            font = QFont("Arial", 11 if self.inspector_mode else 7)
            font.setWeight(QFont.Weight.Bold if self.inspector_mode else QFont.Weight.DemiBold)
            label.setFont(font)
            label.setBrush(QBrush(QColor("#111111" if self.inspector_mode else "#174ea6")))
            if self.inspector_mode:
                label.setPen(QPen(Qt.PenStyle.NoPen))
            label.setFlag(
                QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations,
                True,
            )
            label.setPos(position)
            self.center_label(label)
            label.setZValue(36 if self.inspector_mode else 20)
            self.map_scene.addItem(label)
            self.sector_labels[sector_name] = label

        self.fit_to_sectors()
    
    def tile_zoom_for_view(self) -> int:
        device_pixels = max(1.0, float(self.viewport().devicePixelRatioF()))
        display_scale = max(1e-6, abs(self.transform().m11())) * device_pixels
        detail = self.TILE_ZOOM + ceil(log2(display_scale))
        return max(self.MIN_TILE_ZOOM, min(self.MAX_TILE_ZOOM, detail))

    def _tile_span(self, zoom: int) -> float:
        return self.TILE_SIZE * (2.0 ** (self.TILE_ZOOM - zoom))

    def _visible_tile_set(self, rect: QRectF, zoom: int) -> set[tuple[int, int, int]]:
        span = self._tile_span(zoom)
        max_index = (1 << zoom) - 1
        x0 = max(0, min(max_index, floor(rect.left() / span)))
        x1 = max(0, min(max_index, floor(rect.right() / span)))
        y0 = max(0, min(max_index, floor(rect.top() / span)))
        y1 = max(0, min(max_index, floor(rect.bottom() / span)))
        if rect.right() < 0 or rect.bottom() < 0:
            return set()
        if rect.left() >= self.TILE_SIZE * (1 << self.TILE_ZOOM):
            return set()
        if rect.top() >= self.TILE_SIZE * (1 << self.TILE_ZOOM):
            return set()
        return {(zoom, x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}

    def load_background_tiles(self, rect: QRectF) -> None:
        zoom = self.tile_zoom_for_view()
        keys = self._visible_tile_set(rect, zoom)
        while zoom > self.MIN_TILE_ZOOM and len(keys) > self.MAX_VISIBLE_TILES:
            zoom -= 1
            keys = self._visible_tile_set(rect, zoom)

        padding = self._tile_span(zoom)
        nearby = self._visible_tile_set(
            rect.adjusted(-padding, -padding, padding, padding), zoom
        )
        if len(nearby) <= self.MAX_VISIBLE_TILES:
            keys = nearby

        self.active_tile_zoom = zoom
        self.visible_tile_keys = keys
        obsolete_levels = {key[0] for key in self.tile_items if key[0] != zoom}
        previous_zoom = min(obsolete_levels, key=lambda level: abs(level - zoom)) if obsolete_levels else None
        for key, item in list(self.tile_items.items()):
            if key[0] == zoom and key not in keys:
                self.map_scene.removeItem(item)
                del self.tile_items[key]
            elif key[0] != zoom:
                if key[0] != previous_zoom or not item.sceneBoundingRect().intersects(rect):
                    self.map_scene.removeItem(item)
                    del self.tile_items[key]
                else:
                    item.setZValue(-120)

        for key in keys:
            pixmap = self.tile_cache.get(key)
            if pixmap is not None:
                self.tile_cache.move_to_end(key)
                self.place_tile(key, pixmap)

        center_x = rect.center().x()
        center_y = rect.center().y()
        span = self._tile_span(zoom)
        self.tile_queue = sorted(
            (key for key in keys if key not in self.tile_cache
             and key not in self.pending_tiles.values()),
            key=lambda key: ((key[1] + 0.5) * span - center_x) ** 2
                           + ((key[2] + 0.5) * span - center_y) ** 2,
        )
        self._discard_old_tiles_if_complete()
        self._request_next_tiles()

    def load_visible_tiles(self) -> None:
        if self._is_shutting_down:
            return
        if self.viewport().width() <= 0 or self.viewport().height() <= 0:
            return
        visible = self.mapToScene(self.viewport().rect()).boundingRect()
        self.load_background_tiles(visible)

    def _request_next_tiles(self) -> None:
        if self._is_shutting_down:
            return
        while len(self.pending_tiles) < self.MAX_TILE_REQUESTS and self.tile_queue:
            key = self.tile_queue.pop(0)
            if key not in self.visible_tile_keys or key in self.tile_cache:
                continue
            if key in self.pending_tiles.values():
                continue
            z, x, y = key
            reply = self.network.get(osm_tile_request(z, x, y))
            self.pending_tiles[reply] = key
            reply.finished.connect(lambda r=reply: self.tile_finished(r))

    def tile_finished(self, reply: QNetworkReply) -> None:
        if self._is_shutting_down:
            reply.deleteLater()
            return
        key = self.pending_tiles.pop(reply, None)
        if key is not None and reply.error() == QNetworkReply.NetworkError.NoError:
            pixmap = QPixmap()
            if pixmap.loadFromData(bytes(reply.readAll())):
                self.tile_cache[key] = pixmap
                self.tile_cache.move_to_end(key)
                while len(self.tile_cache) > self.MAX_MEMORY_TILES:
                    self.tile_cache.popitem(last=False)
                if key in self.visible_tile_keys:
                    self.place_tile(key, pixmap)
        reply.deleteLater()
        self._discard_old_tiles_if_complete()
        self._request_next_tiles()

    def shutdown(self) -> None:
        if self._is_shutting_down:
            return
        self._is_shutting_down = True
        self._tile_refresh_timer.stop()
        self.tile_queue.clear()
        self.visible_tile_keys.clear()
        for reply in tuple(self.pending_tiles):
            try:
                reply.finished.disconnect()
            except (RuntimeError, TypeError):
                pass
            try:
                reply.abort()
                reply.deleteLater()
            except RuntimeError:
                pass
        self.pending_tiles.clear()

    def place_tile(self, key: tuple[int, int, int], pixmap: QPixmap) -> None:
        if key in self.tile_items or key not in self.visible_tile_keys:
            return
        zoom, x, y = key
        span = self._tile_span(zoom)
        tile = self.map_scene.addPixmap(pixmap)
        tile.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        tile.setScale(span / self.TILE_SIZE)
        tile.setPos(x * span, y * span)
        tile.setZValue(-100)
        self.tile_items[key] = tile

    def _discard_old_tiles_if_complete(self) -> None:
        if not self.visible_tile_keys.issubset(self.tile_items):
            return
        for key, item in list(self.tile_items.items()):
            if key not in self.visible_tile_keys:
                self.map_scene.removeItem(item)
                del self.tile_items[key]

    def ensure_selected_label(self, sector_name: str) -> None:
        if not self.overlays_visible:
            return
        if sector_name in self.sector_labels:
            return
        position = self.label_positions.get(sector_name)
        if position is None:
            return
        label = QGraphicsSimpleTextItem(sector_name)
        font = QFont("Arial", 11 if self.inspector_mode else 8)
        font.setBold(True)
        label.setFont(font)
        if self.inspector_mode:
            label.setPen(QPen(Qt.PenStyle.NoPen))
        label.setBrush(QBrush(QColor("#111111" if self.inspector_mode else "#063f78")))
        label.setFlag(
            QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations,
            True,
        )
        label.setPos(position)
        self.center_label(label)
        label.setZValue(36 if self.inspector_mode else 25)
        self.map_scene.addItem(label)
        self.sector_labels[sector_name] = label
    
    def highlight_sector(self, sector_name: str | None) -> None:
        self.selected_sector = sector_name
        if sector_name:
            self.ensure_selected_label(sector_name)
        for name, items in self.sector_items.items():
            selected = name == sector_name
            for item in items:
                item.setPen(self.selected_pen(name) if selected else self.normal_pen())
                item.setBrush(self.status_brush(name, selected=selected))
                if selected and self.inspector_mode:
                    boundary = QPen(QColor("#7c3aed"), 2.6)
                    boundary.setCosmetic(True)
                    item.setPen(boundary)
                    fill = QColor("#a78bfa")
                    fill.setAlpha(70)
                    item.setBrush(QBrush(fill))
                item.setZValue(12 if selected else 10)
        for name, label in self.sector_labels.items():
            font = label.font()
            font.setBold(name == sector_name)
            label.setFont(font)
            self.center_label(label)
            label.setBrush(
                QBrush(QColor(
                    "#111111" if self.inspector_mode
                    else "#063f78" if name == sector_name else "#17324a"
                ))
            )
    
    def europe_rect(self) -> QRectF:
        north_west = self.world_point(-15.0 * 60.0, 72.0 * 60.0)
        south_east = self.world_point(40.0 * 60.0, 30.0 * 60.0)
        left = min(north_west.x(), south_east.x())
        top = min(north_west.y(), south_east.y())
        right = max(north_west.x(), south_east.x())
        bottom = max(north_west.y(), south_east.y())
        return QRectF(left, top, right - left, bottom - top)
    
    def fit_to_europe(self) -> None:
        rect = self.europe_rect()
        self.resetTransform()
        self.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)
        self.zoom_level = 0
        self.viewport_changed()
    
    def set_card_reserved_space(self, pixels: int) -> None:
        pixels = max(0, int(pixels))
        if pixels == self.reserved_right_px:
            return
        self.reserved_right_px = pixels
        self.position_osm_attribution()
        if pixels:
            self.keep_sectors_clear_of_card()
        else:
            self.viewport_changed()

    def keep_sectors_clear_of_card(self) -> None:
        if self.map_rect.isEmpty() or not self.reserved_right_px:
            return
        viewport = self.viewport()
        width, height = viewport.width(), viewport.height()
        reserved = min(self.reserved_right_px, max(0, width - 100))
        available = width - reserved
        inset = 12
        scale = self.transform().m11()
        if available <= 2 * inset or height <= 2 * inset or scale <= 0:
            self.fit_to_sectors()
            return

        top_left = self.mapFromScene(self.map_rect.topLeft())
        bottom_right = self.mapFromScene(self.map_rect.bottomRight())
        rect_width = bottom_right.x() - top_left.x()
        rect_height = bottom_right.y() - top_left.y()
        if self.zoom_level != 0:
            focus = self.label_positions.get(self.selected_sector)
            if focus is None:
                focus = self.last_click_scene_pos
            if focus is None:
                focus = self.mapToScene(viewport.rect().center())
            projected = self.mapFromScene(focus)
            preferred_x = max(inset, min(available - inset, projected.x()))
            preferred_y = max(inset, min(height - inset, projected.y()))
            dx = projected.x() - preferred_x
            dy = projected.y() - preferred_y
            if abs(dx) > 0.5 or abs(dy) > 0.5:
                centre = self.mapToScene(viewport.rect().center())
                self.centerOn(QPointF(centre.x() + dx / scale, centre.y() + dy / scale))
                self.viewport_changed()
            return
        if rect_width > available - 2 * inset or rect_height > height - 2 * inset:
            self.fit_to_sectors()
            return

        minimum_delta = bottom_right.x() - (available - inset)
        maximum_delta = top_left.x() - inset
        delta = max(minimum_delta, min(0.0, maximum_delta))
        if abs(delta) > 0.5:
            center = self.mapToScene(viewport.rect().center())
            self.centerOn(QPointF(center.x() + delta / scale, center.y()))
            self.viewport_changed()

    def fit_to_sectors(self) -> None:
        if self.map_rect.isNull() or self.map_rect.isEmpty():
            return
        self.resetTransform()
        if self.reserved_right_px:
            width = max(1, self.viewport().width())
            height = max(1, self.viewport().height())
            reserved = min(self.reserved_right_px, max(0, width - 100))
            available = max(100, width - reserved)
            inset = 12
            scale = min(
                max(1, available - 2 * inset) / self.map_rect.width(),
                max(1, height - 2 * inset) / self.map_rect.height(),
            )
            self.scale(scale, scale)
            focus = QPointF(
                self.map_rect.center().x() + reserved / (2 * scale),
                self.map_rect.center().y(),
            )
            self.centerOn(focus)
        else:
            self.fitInView(self.map_rect, Qt.AspectRatioMode.KeepAspectRatio)
        self.zoom_level = 0
        self.viewport_changed()
    
    def zoom_in(self) -> None:
        self._zoom_by_steps(1.0)

    def zoom_out(self) -> None:
        self._zoom_by_steps(-1.0)

    def wheelEvent(self, event) -> None:
        pixels = event.pixelDelta()
        angle = event.angleDelta()
        control = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        device = event.device()
        device_type = device.type() if device is not None else None
        is_touchpad = device_type == QInputDevice.DeviceType.TouchPad
        is_mouse = device_type == QInputDevice.DeviceType.Mouse
        unidentified_trackpad = (
            not is_mouse and not is_touchpad
            and not pixels.isNull()
            and event.phase() != Qt.ScrollPhase.NoScroll
        )
        if not control and (is_touchpad or unidentified_trackpad):
            dx = pixels.x() if not pixels.isNull() else round(angle.x() / 3)
            dy = pixels.y() if not pixels.isNull() else round(angle.y() / 3)
            if dx or dy:
                self._pan_by_pixels(dx, dy)
        elif not control and not angle.y() and not pixels.y():
            dx = pixels.x() if pixels.x() else round(angle.x() / 3)
            if dx:
                self._pan_by_pixels(dx, 0)
        else:
            delta = angle.y() if angle.y() else pixels.y() * 2.0
            if delta:
                self._zoom_by_steps(delta / 120.0, event.position().toPoint())
        event.accept()
    
    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.center_empty_level_message()
        self.position_osm_attribution()
        if self.reserved_right_px and not self.map_rect.isEmpty():
            QTimer.singleShot(0, self.keep_sectors_clear_of_card)
        else:
            self.viewport_changed()

# ==============================================================================================
# Class: EntriesDayChart
# Description: Continuous, window-based entries curve for one sector and selected day.
#
# Attributes:
#   values                  : Data used by the class.
#   peak_minute             : Data used by the class.
#   peak_count              : Data used by the class.
# ==============================================================================================
class EntriesDayChart(QWidget):
    
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.values: list[tuple[int, int]] = []
        self.peak_minute: int | None = None
        self.peak_count = 0
        self.setFixedHeight(108)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_values(self, values: list[tuple[int, int]]) -> None:
        self.values = values
        if values:
            self.peak_minute, self.peak_count = max(values, key=lambda item: item[1])
        else:
            self.peak_minute, self.peak_count = None, 0
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.fillRect(self.rect(), QColor("#ffffff"))
        left, right, top, bottom = 32.0, self.width() - 43.0, 8.0, self.height() - 25.0
        if right <= left or bottom <= top:
            painter.end()
            return
        max_count = max((count for _, count in self.values), default=0)
        y_max = max(1, max_count)
        painter.setFont(QFont("Arial", 8))
        painter.setPen(QPen(QColor("#e5edf5"), 1))
        for fraction in (0, 0.5, 1):
            y = bottom - fraction * (bottom - top)
            painter.drawLine(QPointF(left, y), QPointF(right, y))
            painter.setPen(QColor("#526579"))
            painter.drawText(QRectF(0, y - 8, left - 5, 16),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                             str(round(y_max * fraction)))
            painter.setPen(QPen(QColor("#e5edf5"), 1))
        painter.setPen(QPen(QColor("#9aabba"), 1))
        painter.drawLine(QPointF(left, top), QPointF(left, bottom))
        painter.drawLine(QPointF(left, bottom), QPointF(right, bottom))
        for minute, alignment in ((0, Qt.AlignmentFlag.AlignLeft),
                                  (720, Qt.AlignmentFlag.AlignHCenter),
                                  (1440, Qt.AlignmentFlag.AlignRight)):
            x = left + (right - left) * minute / 1440
            painter.setPen(QColor("#526579"))
            if minute == 0:
                label_rect = QRectF(x, bottom + 4, 42, 18)
            elif minute == 720:
                label_rect = QRectF(x - 25, bottom + 4, 50, 18)
            else:
                label_rect = QRectF(x - 43, bottom + 4, 43, 18)
            painter.drawText(label_rect, alignment | Qt.AlignmentFlag.AlignTop,
                             f"{minute // 60:02d}:{minute % 60:02d}")
        if self.values:
            points = [QPointF(left + (right-left) * minute / 1440,
                              bottom - count / y_max * (bottom-top))
                      for minute, count in self.values]
            path = QPainterPath(points[0])
            for point in points[1:]:
                path.lineTo(point)
            area = QPainterPath(path)
            area.lineTo(QPointF(points[-1].x(), bottom))
            area.lineTo(QPointF(points[0].x(), bottom))
            area.closeSubpath()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#dbeafe"))
            painter.drawPath(area)
            painter.setPen(QPen(QColor("#2563eb"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
            peak_x = left + (right-left) * (self.peak_minute or 0) / 1440
            peak_y = bottom - self.peak_count / y_max * (bottom-top)
            painter.setPen(QPen(QColor("#1d4ed8"), 1.2))
            painter.setBrush(QColor("#2563eb"))
            painter.drawEllipse(QPointF(peak_x, peak_y), 2.8, 2.8)
        painter.end()

# ==============================================================================================
# Class: SectorInfoCard
# Description: Non-modal sector summary overlaid inside the map viewport.
#
# Attributes:
#   _scroll_area            : Data used by the class.
#   _content_widget         : Data used by the class.
#   name_label              : Data used by the class.
#   level_label             : Data used by the class.
#   entries_value           : Data used by the class.
#   capacity_caption        : Data used by the class.
#   capacity_value          : Data used by the class.
#   utilization_value       : Data used by the class.
#   utilization_bar         : Data used by the class.
#   entries_chart           : Data used by the class.
#   peak_label              : Data used by the class.
#   _preferred_height       : Data used by the class.
# ==============================================================================================
class SectorInfoCard(QFrame):

    close_requested = Signal()
    details_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("sectorCard")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(314)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(30)
        shadow.setColor(QColor(23, 40, 61, 65))
        shadow.setOffset(0, 5)
        self.setGraphicsEffect(shadow)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        self._scroll_area = QScrollArea(self)
        self._scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._scroll_area.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._scroll_area.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollArea > QWidget > QWidget { background: transparent; }"
        )
        outer_layout.addWidget(self._scroll_area)

        self._content_widget = QWidget()
        self._content_widget.setObjectName("sectorCardContent")
        self._content_widget.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self._scroll_area.setWidget(self._content_widget)

        layout = QVBoxLayout(self._content_widget)
        layout.setContentsMargins(12, 10, 12, 9)
        layout.setSpacing(0)

        header = QHBoxLayout()
        eyebrow = QLabel("SECTOR INFORMATION")
        eyebrow.setObjectName("sectorCardEyebrow")
        header.addWidget(eyebrow)
        header.addStretch()
        close_button = QPushButton("×")
        close_button.setObjectName("sectorCardClose")
        close_button.setFixedSize(23, 23)
        close_button.setToolTip("Close sector information")
        close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        close_button.clicked.connect(self.close_requested.emit)
        header.addWidget(close_button)
        layout.addLayout(header)

        layout.addSpacing(4)
        title_row = QHBoxLayout()
        self.name_label = QLabel("-")
        self.name_label.setObjectName("sectorCardName")
        title_row.addWidget(self.name_label)
        title_row.addStretch(1)
        self.level_label = QLabel("FL350")
        self.level_label.setObjectName("sectorCardLevel")
        title_row.addWidget(self.level_label)
        layout.addLayout(title_row)
        layout.addSpacing(7)
        layout.addWidget(self._rule())
        layout.addSpacing(7)

        metrics = QHBoxLayout()
        metrics.setSpacing(7)
        left = QVBoxLayout()
        left.setSpacing(2)
        entries_caption = QLabel("Entries")
        entries_caption.setObjectName("sectorCardCaption")
        left.addWidget(entries_caption)
        self.entries_value = QLabel("-")
        self.entries_value.setObjectName("sectorCardMetric")
        left.addWidget(self.entries_value)
        metrics.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(2)
        self.capacity_caption = QLabel("Capacity · 60 min")
        self.capacity_caption.setObjectName("sectorCardCaption")
        right.addWidget(self.capacity_caption)
        self.capacity_value = QLabel("-")
        self.capacity_value.setObjectName("sectorCardMetric")
        right.addWidget(self.capacity_value)
        metrics.addLayout(right, 1)
        layout.addLayout(metrics)
        layout.addSpacing(7)

        utilization_row = QHBoxLayout()
        title = QLabel("Capacity used")
        title.setObjectName("sectorCardUtilTitle")
        utilization_row.addWidget(title)
        utilization_row.addStretch()
        self.utilization_value = QLabel("-")
        self.utilization_value.setObjectName("sectorCardUtilValue")
        utilization_row.addWidget(self.utilization_value)
        layout.addLayout(utilization_row)
        layout.addSpacing(4)

        self.utilization_bar = QProgressBar()
        self.utilization_bar.setRange(0, 100)
        self.utilization_bar.setValue(0)
        self.utilization_bar.setTextVisible(False)
        self.utilization_bar.setFixedHeight(8)
        self._set_bar_color("#2563eb")
        layout.addWidget(self.utilization_bar)
        layout.addSpacing(7)
        layout.addWidget(self._rule())
        layout.addSpacing(4)

        chart_title = QLabel("Entries over the day")
        chart_title.setObjectName("sectorCardChartTitle")
        layout.addWidget(chart_title)
        layout.addSpacing(1)
        self.entries_chart = EntriesDayChart(self._content_widget)
        layout.addWidget(self.entries_chart)
        layout.addSpacing(11)
        self.peak_label = QLabel("Peak: - entries at --:--")
        self.peak_label.setObjectName("sectorCardPeak")
        self.peak_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(self.peak_label)
        layout.addSpacing(4)
        details_button = QPushButton("View entry details   →")
        details_button.setObjectName("sectorCardDetails")
        details_button.setCursor(Qt.CursorShape.PointingHandCursor)
        details_button.clicked.connect(self.details_requested.emit)
        layout.addWidget(details_button)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Maximum)
        self._preferred_height = 0
        self.hide()

    def preferred_height(self) -> int:
        if self._preferred_height <= 0:
            self._preferred_height = self._content_widget.sizeHint().height()
        return self._preferred_height

    @staticmethod
    def _rule() -> QFrame:
        rule = QFrame()
        rule.setObjectName("sectorCardRule")
        rule.setFixedHeight(1)
        return rule

    def _set_bar_color(self, color: str) -> None:
        self.utilization_bar.setStyleSheet(
            styles.utilization_bar_qss(color)
        )

    def set_sector_data(
        self,
        name: str,
        flight_level: int,
        window_minutes: int,
        entries: int | None,
        capacity: float | None,
        day_values: list[tuple[int, int]] | None = None,
    ) -> None:
        self.name_label.setText(name)
        self.level_label.setText(f"FL{flight_level}")
        self.capacity_caption.setText(f"Capacity · {window_minutes} min")
        self.entries_value.setText("-" if entries is None else str(entries))
        self.capacity_value.setText(format_capacity(capacity))
        self.entries_chart.set_values(day_values or [])
        if day_values:
            peak_minute, peak_count = max(day_values, key=lambda item: item[1])
            self.peak_label.setText(
                f"Peak: {peak_count} entries at {peak_minute // 60:02d}:{peak_minute % 60:02d}"
            )
        else:
            self.peak_label.setText("Peak: - entries at --:--")

        if entries is None or capacity is None or capacity <= 0:
            self.utilization_value.setText("-")
            self.utilization_bar.setValue(0)
            self._set_bar_color("#b7c4d4")
        else:
            percentage = 100.0 * entries / capacity
            self.utilization_value.setText(f"{percentage:.1f}%")
            self.utilization_bar.setValue(max(0, min(100, round(percentage))))
            if percentage > 100:
                color = "#dc2626"
            elif percentage >= 80:
                color = "#f59e0b"
            else:
                color = "#2563eb"
            self._set_bar_color(color)
        self._preferred_height = self._content_widget.sizeHint().height()
        self.adjustSize()

# ==============================================================================================
# Class: SectorFootprintPreview
# Description: Draw the true operational-sector shape, at the Overview flight level.
#
# Attributes:
#   _sector_name            : Data used by the class.
#   _flight_level           : Data used by the class.
#   _status                 : Data used by the class.
#   _shape                  : Data used by the class.
# ==============================================================================================
class SectorFootprintPreview(QFrame):
    
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("entrySectorPreview")
        self.setFixedSize(310, 150)
        self._sector_name = ""
        self._flight_level = 350
        self._status = "normal"
        self._shape = QPainterPath()
        self._shape.setFillRule(Qt.FillRule.OddEvenFill)

    def set_sector_geometry(
        self, name: str | None, geometry, map_view: SectorMapView,
        flight_level: int, status: str | None,
    ) -> None:
        self._sector_name = name or ""
        self._flight_level = flight_level
        self._status = status or "normal"
        shape = QPainterPath()
        shape.setFillRule(Qt.FillRule.OddEvenFill)
        if geometry is not None and not getattr(geometry, "is_empty", True):
            for polygon in map_view.polygon_geometries(geometry):
                for ring in (polygon.exterior, *polygon.interiors):
                    points = QPolygonF([
                        map_view.world_point(lon, lat)
                        for lon, lat in ring.coords
                    ])
                    if len(points) >= 3:
                        shape.addPolygon(points)
                        shape.closeSubpath()
        self._shape = shape
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setPen(QPen(QColor("#dbe4ef"), 1))
        painter.setBrush(QBrush(QColor("#f5f9fd")))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 9, 9)

        preview_font = QFont(self.font())
        preview_font.setPixelSize(13)

        state_colour = {
            "overloaded": "#dc2626",
            "warning": "#f59e0b",
        }.get(self._status, "#2563eb")
        state_text = {
            "overloaded": ">100%",
            "warning": "80–100%",
        }.get(self._status, "<80%")
        painter.setBrush(QColor(state_colour))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(self.width() - 101, 12, 9, 9)
        painter.setPen(QColor("#51657b"))
        painter.setFont(preview_font)
        painter.drawText(QRectF(self.width() - 87, 5, 77, 25),
                         Qt.AlignmentFlag.AlignVCenter, state_text)

        if self._shape.isEmpty():
            painter.setPen(QColor("#8594a5"))
            painter.drawText(self.rect().adjusted(10, 28, -10, -20),
                             Qt.AlignmentFlag.AlignCenter, "No sector geometry")
            painter.end()
            return

        bounds = self._shape.boundingRect()
        drawing_area = QRectF(13, 28, self.width() - 26, self.height() - 58)
        width = max(bounds.width(), 1e-9)
        height = max(bounds.height(), 1e-9)
        scale = min(drawing_area.width() / width, drawing_area.height() / height) * 0.91
        centre = drawing_area.center()
        painter.save()
        painter.translate(centre.x(), centre.y())
        painter.scale(scale, scale)
        painter.translate(-bounds.center().x(), -bounds.center().y())
        fill = QColor({
            "overloaded": "#dc2626",
            "warning": "#f59e0b",
        }.get(self._status, "#6fa9d2"))
        fill.setAlpha(195 if self._status != "normal" else 235)
        painter.setBrush(fill)
        outline = QColor({
            "overloaded": "#b91c1c",
            "warning": "#ea8a00",
        }.get(self._status, "#2563eb"))
        stroke = QPen(outline, 1.8)
        stroke.setCosmetic(True)
        painter.setPen(stroke)
        painter.drawPath(self._shape)
        painter.restore()
        painter.setPen(QColor("#50667d"))
        footer_font = QFont(preview_font)
        footer_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(footer_font)
        painter.drawText(QRectF(10, self.height() - 27, self.width() - 20, 22),
                         Qt.AlignmentFlag.AlignCenter,
                         f"{self._sector_name}  ·  FL{self._flight_level}")
        painter.end()

# ==============================================================================================
# Class: MainWindow
# Description: Defines the main window and groups its related data and behaviour.
#
# Attributes:
#   airspace                : Data used by the class.
#   trajectories            : Data used by the class.
#   trajectories_by_id      : Data used by the class.
#   entries                 : Data used by the class.
#   entry_index             : Data used by the class.
#   entry_thread            : Data used by the class.
#   _data_ready             : Data used by the class.
#   entry_delay_timer       : Data used by the class.
#   playback_timer          : Data used by the class.
#   trajectory_bounds       : Data used by the class.
#   traffic_start_times     : Data used by the class.
#   traffic_end_times       : Data used by the class.
#   _active_sector_count    : Data used by the class.
#   current_sector_name     : Data used by the class.
#   _card_focus_scene_pos   : Data used by the class.
#   _card_reposition_timer  : Data used by the class.
#   _refreshing_sectors     : Data used by the class.
#   _timeline_key           : Data used by the class.
#   _allow_exact_time       : Data used by the class.
#   capacities              : Data used by the class.
#   capacity_by_sector      : Data used by the class.
#   cos_dates_by_centre     : Data used by the class.
#   file_paths              : Data used by the class.
#   file_inputs             : Data used by the class.
#   file_requirement_labels : Data used by the class.
#   browse_buttons          : Data used by the class.
# ==============================================================================================
class MainWindow(QMainWindow):

    def __init__(self) -> None:
        super().__init__()
        self.airspace = None
        self.trajectories = []
        self.trajectories_by_id = {}
        self.entries = []
        self.entry_index: EntryWindowIndex | None = None
        self.entry_thread: EntriesThread | None = None
        self._data_ready = False
        self.entry_delay_timer = QTimer(self)
        self.entry_delay_timer.setSingleShot(True)
        self.entry_delay_timer.setInterval(350)
        self.entry_delay_timer.timeout.connect(self.start_entry_calculation)
        self.playback_timer = QTimer(self)
        self.playback_timer.setInterval(800)
        self.playback_timer.timeout.connect(self.advance_playback)
        self.trajectory_bounds: tuple[datetime, datetime] | None = None
        self.traffic_start_times: list[datetime] = []
        self.traffic_end_times: list[datetime] = []
        self._active_sector_count = 0
        self.current_sector_name: str | None = None
        self._card_focus_scene_pos: QPointF | None = None
        self._card_reposition_timer = QTimer(self)
        self._card_reposition_timer.setSingleShot(True)
        self._card_reposition_timer.setInterval(45)
        self._card_reposition_timer.timeout.connect(self.position_sector_card)
        self._refreshing_sectors = False
        self._timeline_key = None
        self._allow_exact_time = False
        self.capacities = []
        self.capacity_by_sector: dict[str, int] = {}
        self.cos_dates_by_centre: dict[str, set] = {}
        self.file_paths: dict[str, Path] = {}
        self.file_inputs: dict[str, QLineEdit] = {}
        self.file_requirement_labels: dict[str, QLabel] = {}
        self.browse_buttons: dict[str, QPushButton] = {}
        app = QApplication.instance()
        if app is not None:
            app.setApplicationName("Project 1")
            app.setApplicationDisplayName("Project 1: Trajectory Entries and Sector Demand")
        self.setWindowTitle("Project 1: Trajectory Entries and Sector Demand")
        self.resize(1500, 940)
        self.build_ui()
        self.apply_style()
        self._apply_windows_arrow_compatibility()
        self.show_files_page()
    
    def build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(28, 13, 28, 13)
        layout.setSpacing(0)
        layout.addWidget(self.create_top_nav())
        layout.addSpacing(16)
        self.pages = QStackedWidget()
        self.files_page = self.create_files_page()
        self.overview_page = self.create_overview_page()
        self.entries_page = self.create_entries_page()
        self.export_page = self.create_export_page()
        self.pages.addWidget(self.files_page)
        self.pages.addWidget(self.overview_page)
        self.pages.addWidget(self.entries_page)
        self.pages.addWidget(self.export_page)
        layout.addWidget(self.pages)
    
    def create_top_nav(self) -> QFrame:
        nav = QFrame()
        nav.setObjectName("topNav")
        layout = QHBoxLayout(nav)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(4)
        self.files_button = QPushButton("Files")
        self.files_button.setObjectName("navButton")
        self.files_button.setCheckable(True)
        self.overview_button = QPushButton("Overview")
        self.overview_button.setObjectName("navButton")
        self.overview_button.setCheckable(True)
        self.entries_button = QPushButton("Entry details")
        self.entries_button.setObjectName("navButton")
        self.entries_button.setCheckable(True)
        self.export_button = QPushButton("Export results")
        self.export_button.setObjectName("navButton")
        self.export_button.setCheckable(True)

        self.overview_button.hide()
        self.entries_button.hide()
        self.export_button.hide()

        group = QButtonGroup(self)
        group.setExclusive(True)
        group.addButton(self.files_button)
        group.addButton(self.overview_button)
        group.addButton(self.entries_button)
        group.addButton(self.export_button)
        self.files_button.clicked.connect(self.show_files_page)
        self.overview_button.clicked.connect(self.show_overview_page)
        self.entries_button.clicked.connect(self.show_entries_page)
        self.export_button.clicked.connect(self.show_export_page)
        layout.addWidget(self.files_button)
        layout.addWidget(self.overview_button)
        layout.addWidget(self.entries_button)
        layout.addWidget(self.export_button)
        layout.addStretch()
        return nav
    
    def set_data_navigation_visible(self, visible: bool) -> None:
        self.overview_button.setVisible(visible)
        self.entries_button.setVisible(visible)
        self.export_button.setVisible(visible)

    def show_files_page(self) -> None:
        self.stop_playback()
        if hasattr(self, "sector_card") and not self.sector_card.isHidden():
            self.close_sector_card()
        self.pages.setCurrentWidget(self.files_page)
        self.files_button.setChecked(True)
    
    def show_overview_page(self) -> None:
        self.pages.setCurrentWidget(self.overview_page)
        self.overview_button.setChecked(True)
        QTimer.singleShot(
            0, lambda: self.sector_map.setFocus(Qt.FocusReason.OtherFocusReason)
        )

    def show_entries_page(self) -> None:
        self.stop_playback()
        if hasattr(self, "sector_card") and not self.sector_card.isHidden():
            self.close_sector_card()
        self.pages.setCurrentWidget(self.entries_page)
        self.entries_button.setChecked(True)
        self.ensure_entries_sector_selected()

    def show_export_page(self) -> None:
        self.stop_playback()
        if hasattr(self, "sector_card") and not self.sector_card.isHidden():
            self.close_sector_card()
        self.pages.setCurrentWidget(self.export_page)
        self.export_button.setChecked(True)
        self.refresh_export_parameters()

    def ensure_entries_sector_selected(self) -> None:
        if self.entry_sector_input.count() == 0:
            return
        names = [self.entry_sector_input.itemText(i)
                 for i in range(self.entry_sector_input.count())]
        if self.current_sector_name in names:
            if self.entry_sector_input.currentText() != self.current_sector_name:
                self.entry_sector_input.setCurrentText(self.current_sector_name)
            return
        self.entry_sector_input.setCurrentIndex(0)
        self.select_sector_from_entries(self.entry_sector_input.currentText())

    def update_entry_sector_preview(self, sector_name: str | None) -> None:
        geometry = None
        if sector_name and self.airspace is not None:
            sector = self.airspace.operational_sector(sector_name)
            if sector is not None:
                geometry = self.sector_map.geometry_at_level(
                    sector, self.flight_level_input.value()
                )
        self.entry_sector_preview.set_sector_geometry(
            sector_name, geometry, self.sector_map,
            self.flight_level_input.value(),
            self.sector_map.sector_statuses.get(sector_name) if sector_name else None,
        )

    def create_files_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        panel = QFrame()
        panel.setObjectName("panel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(30, 26, 30, 28)
        panel_layout.setSpacing(10)
        header = QHBoxLayout()
        header_text = QVBoxLayout()
        title = QLabel("Input files")
        title.setObjectName("pageTitle")
        description = QLabel(
            "Select the project input files. The selected filename is shown next to each input."
        )
        description.setObjectName("description")
        header_text.addWidget(title)
        header_text.addWidget(description)
        self.files_status = QLabel()
        self.files_status.setObjectName("fileProgress")
        self.files_status.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        header.addLayout(header_text)
        header.addStretch()
        header.addWidget(self.files_status)
        panel_layout.addLayout(header)
        panel_layout.addSpacing(12)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(12)
        for row, (key, (description_text, extension, required)) in enumerate(FILE_TYPES.items()):
            type_label = QLabel(key)
            type_label.setObjectName("fileType")
            description_label = QLabel(description_text)
            description_label.setObjectName("fileDescription")
            filename = QLineEdit()
            filename.setReadOnly(True)
            filename.setPlaceholderText("No file selected")
            browse = QPushButton("Browse")
            browse.setObjectName("browseButton")
            browse.clicked.connect(
                lambda checked=False, file_key=key: self.select_file(file_key)
            )
            requirement = QLabel("Required" if required else "Optional")
            requirement.setObjectName("requiredTag" if required else "optionalTag")
            requirement.setAlignment(Qt.AlignCenter)
            self.file_inputs[key] = filename
            self.file_requirement_labels[key] = requirement
            self.browse_buttons[key] = browse
            grid.addWidget(type_label, row, 0)
            grid.addWidget(description_label, row, 1)
            grid.addWidget(filename, row, 2)
            grid.addWidget(requirement, row, 3)
            grid.addWidget(browse, row, 4)
        grid.setColumnStretch(2, 1)
        panel_layout.addLayout(grid)
        panel_layout.addSpacing(12)
        self.load_progress_label = QLabel("")
        self.load_progress_label.setObjectName("loadProgressLabel")
        self.load_progress_label.hide()
        self.load_progress = QProgressBar()
        self.load_progress.setObjectName("loadProgressBar")
        self.load_progress.setRange(0, 100)
        self.load_progress.setValue(0)
        self.load_progress.setFormat("%p%")
        self.load_progress.setTextVisible(True)
        self.load_progress.setFixedHeight(19)
        self.load_progress.hide()
        panel_layout.addWidget(self.load_progress_label)
        panel_layout.addWidget(self.load_progress)
        panel_layout.addSpacing(8)
        bottom = QHBoxLayout()
        self.default_files_button = QPushButton("Default files")
        self.default_files_button.clicked.connect(self.load_default_files)
        self.load_button = QPushButton("Load data")
        self.load_button.setObjectName("primaryButton")
        self.load_button.clicked.connect(self.load_data)
        bottom.addStretch()
        bottom.addWidget(self.default_files_button)
        bottom.addWidget(self.load_button)
        panel_layout.addLayout(bottom)
        layout.addWidget(panel)
        layout.addStretch()
        self.update_files_status()
        return page
    
    def select_file(self, key: str) -> None:
        _, extension, required = FILE_TYPES[key]
        filename, _ = QFileDialog.getOpenFileName(
            self,
            f"Select {key} file",
            "",
            f"{key} files ({extension});;All files (*)",
        )
        if not filename:
            return
        path = Path(filename)
        self.file_paths[key] = path
        self.file_inputs[key].setText(path.name)
        self.file_inputs[key].setToolTip(str(path))
        requirement = self.file_requirement_labels[key]
        requirement.setText("Accepted")
        requirement.setObjectName("acceptedTag")
        requirement.style().unpolish(requirement)
        requirement.style().polish(requirement)
        requirement.update()
        self.update_files_status()
    
    def load_default_files(self) -> None:
        data_dir = Path(__file__).resolve().parents[2] / "data"
        if not data_dir.exists():
            QMessageBox.warning(
                self,
                "Default files",
                f"Data folder not found:\n{data_dir}",
            )
            return
        missing = []
        for key, default_name in DEFAULT_FILES.items():
            path = data_dir / default_name
            if not path.exists():
                extension = FILE_TYPES[key][1]
                candidates = sorted(data_dir.glob(extension))
                if candidates:
                    path = candidates[0]
                else:
                    missing.append(default_name)
                    continue
            self.file_paths[key] = path
            self.file_inputs[key].setText(path.name)
            self.file_inputs[key].setToolTip(str(path))
            requirement = self.file_requirement_labels[key]
            requirement.setText("Accepted")
            requirement.setObjectName("acceptedTag")
            requirement.style().unpolish(requirement)
            requirement.style().polish(requirement)
            requirement.update()
        self.update_files_status()
        if missing:
            QMessageBox.warning(
                self,
                "Default files",
                "These files were not found in data/:\n\n"
                + "\n".join(missing),
            )
    
    def update_files_status(self) -> None:
        required_keys = [key for key, (_, _, required) in FILE_TYPES.items() if required]
        selected = sum(key in self.file_paths for key in required_keys)
        self.files_status.setText(f"{selected} / {len(required_keys)} required files selected")
    
    def update_load_progress(self, value: int, text: str) -> None:
        self.load_progress.setValue(value)
        self.load_progress_label.setText(text)
        QApplication.processEvents()
    
    def set_loading_state(self, loading: bool) -> None:
        self.load_button.setEnabled(not loading)
        self.default_files_button.setEnabled(not loading)
        for button in self.browse_buttons.values():
            button.setEnabled(not loading)
    
    def create_overview_page(self) -> QWidget:
        page = QWidget()
        main_layout = QVBoxLayout(page)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(12)
        controls = QFrame()
        controls.setObjectName("controls")
        controls_container = QVBoxLayout(controls)
        controls_container.setContentsMargins(18, 10, 18, 10)
        controls_container.setSpacing(7)
        controls_layout = QHBoxLayout()
        controls_layout.addWidget(QLabel("Date"))
        self.date_input = QDateEdit()
        self.date_input.setCalendarPopup(True)
        self.date_input.setDisplayFormat("dd/MM/yyyy")
        self.date_input.setMinimumWidth(125)
        self.date_input.setDate(QDate.currentDate())
        self.date_input.dateChanged.connect(self.refresh_active_sectors)
        controls_layout.addWidget(self.date_input)
        controls_layout.addSpacing(12)
        controls_layout.addWidget(QLabel("Window"))
        self.window_input = CleanSpinBox()
        self.window_input.setRange(1, 180)
        self.window_input.setValue(60)
        self.window_input.setSuffix(" min")
        self.window_input.valueChanged.connect(self.refresh_entry_counts)
        controls_layout.addWidget(self.window_input)
        controls_layout.addSpacing(12)
        controls_layout.addWidget(QLabel("Step"))
        self.step_input = CleanSpinBox()
        self.step_input.setRange(1, 60)
        self.step_input.setValue(5)
        self.step_input.setSuffix(" min")
        self.step_input.setKeyboardTracking(False)
        self.step_input.valueChanged.connect(self.update_timeline_step)
        controls_layout.addWidget(self.step_input)
        controls_layout.addSpacing(12)
        controls_layout.addWidget(QLabel("Centre"))
        self.centre_input = QComboBox()
        self.centre_input.setView(QListView())
        self.centre_input.setMinimumWidth(155)
        self.centre_input.setMaxVisibleItems(12)
        self.centre_input.addItem("All centres")
        self.centre_input.currentTextChanged.connect(self.refresh_active_sectors)
        controls_layout.addWidget(self.centre_input)
        controls_layout.addSpacing(12)
        controls_layout.addWidget(QLabel("Flight level"))
        self.flight_level_input = CleanSpinBox()
        self.flight_level_input.setRange(0, 660)
        self.flight_level_input.setSingleStep(5)
        self.flight_level_input.setValue(350)
        self.flight_level_input.setPrefix("FL")
        self.flight_level_input.setMinimumWidth(90)
        self.flight_level_input.valueChanged.connect(self.refresh_active_sectors)
        controls_layout.addWidget(self.flight_level_input)
        controls_layout.addStretch()
        self.airspace_status = QLabel("Data not loaded")
        self.airspace_status.setObjectName("status")
        controls_layout.addWidget(self.airspace_status)
        controls_container.addLayout(controls_layout)

        parameters_layout = QHBoxLayout()
        parameters_layout.setSpacing(10)
        parameters_layout.addWidget(QLabel("Minimum time in sector"))
        self.minimum_time_input = CleanSpinBox()
        self.minimum_time_input.setRange(0, 3600)
        self.minimum_time_input.setValue(30)
        self.minimum_time_input.setSuffix(" s")
        self.minimum_time_input.setMinimumWidth(95)
        self.minimum_time_input.valueChanged.connect(self.entry_parameters_changed)
        parameters_layout.addWidget(self.minimum_time_input)
        parameters_layout.addSpacing(15)
        parameters_layout.addWidget(QLabel("Reentry time"))
        self.reentry_time_input = CleanSpinBox()
        self.reentry_time_input.setRange(0, 3600)
        self.reentry_time_input.setValue(60)
        self.reentry_time_input.setSuffix(" s")
        self.reentry_time_input.setMinimumWidth(95)
        self.reentry_time_input.valueChanged.connect(self.entry_parameters_changed)
        parameters_layout.addWidget(self.reentry_time_input)
        parameters_layout.addSpacing(15)
        for spinbox in (
            self.window_input, self.step_input, self.flight_level_input,
            self.minimum_time_input, self.reentry_time_input,
        ):
            spinbox.editingFinished.connect(
                lambda box=spinbox: QTimer.singleShot(0, box._clear_arrow_focus)
            )
        self.entry_calculation_status = QLabel("Load data to calculate entries")
        self.entry_calculation_status.setObjectName("hint")
        self.entry_calculation_status.setFixedWidth(460)
        parameters_layout.addWidget(self.entry_calculation_status)
        self.entry_progress = QProgressBar()
        self.entry_progress.setObjectName("entryProgressBar")
        self.entry_progress.setRange(0, 100)
        self.entry_progress.setValue(0)
        self.entry_progress.setFormat("%p%")
        self.entry_progress.setTextVisible(True)
        self.entry_progress.setFixedHeight(19)
        progress_policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        progress_policy.setRetainSizeWhenHidden(True)
        self.entry_progress.setSizePolicy(progress_policy)
        self.entry_progress.hide()
        parameters_layout.addWidget(self.entry_progress, 1)
        controls_container.addLayout(parameters_layout)
        main_layout.addWidget(controls)
        content = QSplitter(Qt.Orientation.Horizontal)
        content.setChildrenCollapsible(False)
        content.setHandleWidth(8)
        left_panel = QFrame()
        left_panel.setObjectName("panel")
        left_panel.setMinimumWidth(310)
        left_layout = QVBoxLayout(left_panel)
        left_layout.setSpacing(12)
        sector_title = QLabel("Sectors")
        sector_title.setObjectName("sectionTitle")
        sector_title_row = QHBoxLayout()
        sector_title_row.addWidget(sector_title)
        sector_title_row.addStretch()
        self.hotspot_button = QPushButton("Find hotspots")
        self.hotspot_button.setObjectName("mapButton")
        
        self.hotspot_button.setEnabled(False)
        self.hotspot_button.clicked.connect(self.show_hotspot_explorer)
        sector_title_row.addWidget(self.hotspot_button)
        left_layout.addLayout(sector_title_row)
        self.sector_search = QLineEdit()
        self.sector_search.setPlaceholderText("Find sector...")
        self.sector_search.textChanged.connect(self.filter_sector_table)
        left_layout.addWidget(self.sector_search)
        self.sector_table = QTableWidget()
        self.sector_table.setColumnCount(3)
        self.sector_table.setItemDelegate(StatusColourSelectionDelegate(self.sector_table))
        self.sector_table.setHorizontalHeaderLabels(["Sector", "Entries", "Capacity"])
        self.sector_table.horizontalHeaderItem(1).setToolTip(
            "Entries within the selected time window, at all flight levels."
        )
        self.sector_table.horizontalHeaderItem(2).setToolTip(
            "Capacity for the selected Window, calculated from the hourly CSV capacity."
        )
        self.sector_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.sector_table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sector_table.verticalHeader().setVisible(False)
        self.sector_table.setAlternatingRowColors(False)
        self.sector_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.sector_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.sector_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.sector_table.itemSelectionChanged.connect(self.update_selected_sector)
        self.sector_table.cellClicked.connect(self.show_sector_card_from_table)
        left_layout.addWidget(self.sector_table, 1)
        content.addWidget(left_panel)

        map_panel = QFrame()
        map_panel.setObjectName("mapPanel")
        map_layout = QVBoxLayout(map_panel)
        map_header = QHBoxLayout()
        map_title = QLabel("Sector map")
        map_title.setObjectName("sectionTitle")
        self.map_level_label = QLabel("FL350")
        self.map_level_label.setObjectName("mapLevelTag")
        selected_legend = QLabel("● <80% capacity")
        selected_legend.setObjectName("selectedLegend")
        warning_legend = QLabel("● 80–100% capacity")
        warning_legend.setObjectName("warningLegend")
        overloaded_legend = QLabel("● Overloaded >100%")
        overloaded_legend.setObjectName("overloadedLegend")
        fit_button = QPushButton("Fit")
        fit_button.setObjectName("mapButton")
        fit_button.setFixedWidth(55)
        map_header.addWidget(map_title)
        map_header.addSpacing(12)
        map_header.addWidget(self.map_level_label)
        map_header.addStretch()
        map_header.addWidget(selected_legend)
        map_header.addSpacing(8)
        map_header.addWidget(warning_legend)
        map_header.addSpacing(8)
        map_header.addWidget(overloaded_legend)
        map_header.addSpacing(10)
        zoom_out_button = QPushButton("−")
        zoom_out_button.setObjectName("zoomButton")
        zoom_out_button.setFixedSize(34, 30)
        zoom_in_button = QPushButton("+")
        zoom_in_button.setObjectName("zoomButton")
        zoom_in_button.setFixedSize(34, 30)
        map_header.addWidget(zoom_out_button)
        map_header.addWidget(zoom_in_button)
        map_header.addWidget(fit_button)
        map_layout.addLayout(map_header)
        map_2d = SectorMapView()
        map_2d.setObjectName("sectorMapView")
        self.sector_map = SectorMapSwitcher(map_2d)
        self.sector_map.context_provider = self._active_sectors_any_level
        self.sector_map.sector_clicked.connect(self.show_sector_card_from_map)
        self.sector_map.view_changed.connect(self.schedule_sector_card_position)
        self.sector_map.section_expanded_changed.connect(self.on_section_expanded_changed)
        map_header.insertSpacing(map_header.indexOf(self.map_level_label) + 1, 12)
        map_header.insertWidget(
            map_header.indexOf(self.map_level_label) + 2,
            self.sector_map.mode_switch,
        )
        self.sector_card = SectorInfoCard(self.sector_map.viewport())
        self.sector_card.close_requested.connect(self.close_sector_card)
        self.sector_card.details_requested.connect(self.open_card_entry_details)
        self._sector_map_viewport = self.sector_map.viewport()
        self._sector_map_viewport.installEventFilter(self)
        zoom_out_button.clicked.connect(self.sector_map.zoom_out)
        zoom_in_button.clicked.connect(self.sector_map.zoom_in)
        fit_button.clicked.connect(self.sector_map.fit_to_sectors)
        map_layout.addWidget(self.sector_map, 1)
        map_panel.setMinimumHeight(250)
        content.addWidget(map_panel)
        content.setStretchFactor(0, 0)
        content.setStretchFactor(1, 1)
        content.setSizes([350, 1060])
        main_layout.addWidget(content, 1)
        timeline = QFrame()
        timeline.setObjectName("controls")
        timeline_layout = QGridLayout(timeline)
        timeline_layout.setContentsMargins(16, 10, 16, 10)
        timeline_layout.setHorizontalSpacing(12)
        timeline_layout.setVerticalSpacing(5)
        timeline_layout.setColumnStretch(1, 1)
        timeline_layout.setColumnMinimumWidth(2, 28)
        timeline_layout.setColumnStretch(2, 0)

        playback_controls = QHBoxLayout()
        playback_controls.setContentsMargins(0, 0, 0, 0)
        playback_controls.setSpacing(6)
        previous_button = QPushButton("◀")
        next_button = QPushButton("▶")
        self.play_button = QPushButton("▶ Play")
        self.play_button.setObjectName("playButton")
        self.play_button.setEnabled(False)
        self.play_button.clicked.connect(self.toggle_playback)
        self.time_label = QLabel("10:00")
        self.time_label.setObjectName("timeLabel")
        self.time_slider = QSlider(Qt.Horizontal)
        self.time_slider.setRange(0, 24 * 60 - 1)
        self.time_slider.setValue(10 * 60)
        self.time_slider.valueChanged.connect(self.update_time)
        self.time_slider.sliderPressed.connect(self.stop_playback)
        self.update_timeline_step(self.step_input.value())
        previous_button.clicked.connect(lambda: self.change_time(-1))
        next_button.clicked.connect(lambda: self.change_time(1))
        playback_controls.addWidget(previous_button)
        playback_controls.addWidget(self.play_button)
        playback_controls.addWidget(next_button)
        playback_controls.addSpacing(12)
        playback_controls.addWidget(self.time_label)
        timeline_layout.addLayout(playback_controls, 0, 0)
        timeline_layout.addWidget(self.time_slider, 0, 1)

        self.config_marker_label = QLabel("Configuration changes")
        self.config_marker_label.setObjectName("configurationChangesLabel")
        self.config_marker_label.setToolTip(
            "COS/CFG openings, closures and configuration transitions that change "
            "the operational sectors visible at the selected FL and Centre. "
            "Window and Step do not change the exact COS transition times."
        )
        self.configuration_timeline = ConfigurationTimeline()
        self.configuration_timeline.change_clicked.connect(self.jump_to_configuration_change)
        timeline_layout.addWidget(self.config_marker_label, 1, 0)
        timeline_layout.addWidget(self.configuration_timeline, 1, 1)
        main_layout.addWidget(timeline)
        return page
    
    def _make_export_info_button(self, title: str, description: str) -> QPushButton:
        info = QPushButton("i")
        info.setObjectName("entryInfoButton")
        info.setFixedSize(29, 29)
        info.setCursor(Qt.CursorShape.PointingHandCursor)
        info.setAccessibleName(f"Information about {title}")
        info.clicked.connect(
            lambda checked=False, heading=title, explanation=description:
                self.show_entry_action_information(heading, explanation)
        )
        return info

    def create_export_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        panel = QFrame()
        panel.setObjectName("panel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(25, 20, 25, 22)
        panel_layout.setSpacing(16)

        heading = QLabel("Export results")
        heading.setObjectName("pageTitle")
        panel_layout.addWidget(heading)

        self.export_parameters_label = QLabel("Load data to enable CSV exports")
        self.export_parameters_label.setObjectName("exportParameters")
        self.export_parameters_label.setWordWrap(True)
        panel_layout.addWidget(self.export_parameters_label)

        entries_group = self._export_group("Sector entries", "Entries detected in the loaded data, using the current Minimum time in sector and Reentry time.")
        entries_content = entries_group.layout()
        self.export_entries_button = QPushButton("Export all entries CSV")
        self.export_entries_button.setObjectName("primaryButton")
        self.export_entries_button.setEnabled(False)
        self.export_entries_button.clicked.connect(self.export_all_entries)
        self._add_export_action(
            entries_content, "All entries",
            "Every detected entry in the loaded data, across all dates and sectors.",
            self.export_entries_button,
            "Export all entries CSV",
            "Exports all entries calculated with the current Minimum time in sector "
            "and Reentry time, across all loaded dates and sectors.\n\n"
            "CSV columns:\n"
            "• Trajectory: flight ID\n"
            "• Date: entry date (YYYY-MM-DD)\n"
            "• Sector: operational sector\n"
            "• Entry / Exit: time (HH:MM:SS)\n"
            "• Duration: duration in seconds (rounded)\n\n"
        )
        self.export_window_button = QPushButton("Export window entries CSV")
        self.export_window_button.setEnabled(False)
        self.export_window_button.clicked.connect(self.export_window_entries)
        self._add_export_action(
            entries_content, "Selected window — entries",
            "Entries from every sector whose entry time is inside the Overview Window.",
            self.export_window_button,
            "Export window entries CSV",
            "Exports detected entries whose entry timestamps are in the Overview "
            "[start time, start time + Window) interval.\n\n"
            "CSV columns:\n"
            "• Trajectory: flight ID\n"
            "• Date: entry date (YYYY-MM-DD)\n"
            "• Sector: operational sector\n"
            "• Entry / Exit: time (HH:MM:SS)\n"
            "• Duration: duration in seconds (rounded)\n\n"
        )
        panel_layout.addWidget(entries_group)

        demand_group = self._export_group("Sector demand", "Entries and scaled capacity, using the same rules as the Overview table.")
        demand_content = demand_group.layout()
        self.export_demand_day_button = QPushButton("Export daily demand CSV")
        self.export_demand_day_button.setObjectName("primaryButton")
        self.export_demand_day_button.setEnabled(False)
        self.export_demand_day_button.clicked.connect(self.export_daily_demand)
        self._add_export_action(
            demand_content, "Entire selected day - demand",
            "Demand for each Step during the selected day, using the current Window, Centre and FL.",
            self.export_demand_day_button,
            "Export daily demand CSV",
            "Calculates demand from 00:00 to the last Step start of the selected "
            "Overview date. For each time, it uses [start time, start time + Window) "
            "and includes sectors active at the start and visible at the selected FL.\n\n"
            "CSV columns:\n"
            "• Sector: operational sector\n"
            "• WindowStart: start of the time window (HH:MM:SS)\n"
            "• WindowEnd: end of the time window (HH:MM:SS)\n"
            "• Entries: number of detected entries\n"
            "• Capacity: scaled capacity\n"
            "• UsagePercent: percentage of capacity used\n"
            "• Overloaded: boolean indicating if the sector is overloaded\n"
            "Capacity is scaled from the hourly CSV by Window / 60."
        )
        self.export_demand_window_button = QPushButton("Export window demand CSV")
        self.export_demand_window_button.setEnabled(False)
        self.export_demand_window_button.clicked.connect(self.export_window_demand)
        self._add_export_action(
            demand_content, "Selected window — demand",
            "All sectors shown in Overview at the current time considering the Window.",
            self.export_demand_window_button,
            "Export window demand CSV",
            "Exports the Overview sector table for the currently selected Date, "
            "Time, Centre and FL, with the current Window.\n\n"
            "CSV columns:\n"
            "• Sector: operational sector\n"
            "• WindowStart: start of the time window (HH:MM:SS)\n"
            "• WindowEnd: end of the time window (HH:MM:SS)\n"
            "• Entries: number of detected entries\n"
            "• Capacity: scaled capacity\n"
            "• UsagePercent: percentage of capacity used\n"
            "• Overloaded: boolean indicating if the sector is overloaded\n"
            "Capacity is scaled from the hourly CSV by Window / 60."
        )
        panel_layout.addWidget(demand_group)

        self.export_result_status = QLabel("")
        self.export_result_status.setObjectName("hint")
        self.export_result_status.setWordWrap(True)
        panel_layout.addWidget(self.export_result_status)
        panel_layout.addStretch()
        layout.addWidget(panel, 1)
        return page

    @staticmethod
    def _export_group(title: str, subtitle: str) -> QFrame:
        group = QFrame()
        group.setObjectName("exportGroup")
        body = QVBoxLayout(group)
        body.setContentsMargins(18, 15, 18, 15)
        body.setSpacing(11)
        label = QLabel(title)
        label.setObjectName("exportGroupTitle")
        body.addWidget(label)
        desc = QLabel(subtitle)
        desc.setObjectName("exportGroupDescription")
        desc.setWordWrap(True)
        body.addWidget(desc)
        return group

    def _add_export_action(
        self, parent: QVBoxLayout, title: str, subtitle: str,
        action_button: QPushButton, help_title: str, help_text: str,
    ) -> None:
        row = QHBoxLayout()
        row.setSpacing(13)
        labels = QVBoxLayout()
        labels.setSpacing(3)
        name = QLabel(title)
        name.setObjectName("exportActionTitle")
        labels.addWidget(name)
        description = QLabel(subtitle)
        description.setObjectName("exportActionDescription")
        description.setWordWrap(True)
        labels.addWidget(description)
        row.addLayout(labels, 1)
        action_button.setMinimumWidth(230)
        row.addWidget(action_button)
        row.addWidget(self._make_export_info_button(help_title, help_text))
        parent.addLayout(row)

    def refresh_export_parameters(self) -> None:
        if not hasattr(self, "export_parameters_label"):
            return
        moment = self.selected_datetime()
        centre = self.centre_input.currentText()
        self.export_parameters_label.setText(
            f"Overview settings  ·  {moment:%d/%m/%Y %H:%M}  ·  "
            f"Window {self.window_input.value()} min  ·  "
            f"Step {self.step_input.value()} min  ·  {centre}  ·  "
            f"FL{self.flight_level_input.value()}  ·  "
            f"Minimum time in sector {self.minimum_time_input.value()} s  ·  "
            f"Reentry time {self.reentry_time_input.value()} s"
        )

    def create_entries_page(self) -> QWidget:
        page = QWidget()
        main_layout = QVBoxLayout(page)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(12)

        entry_panel = QFrame()
        entry_panel.setObjectName("panel")
        entry_layout = QVBoxLayout(entry_panel)
        entry_layout.setContentsMargins(18, 16, 18, 18)
        entry_layout.setSpacing(12)

        entry_header = QHBoxLayout()
        entry_header.setSpacing(18)
        header_left = QVBoxLayout()
        header_left.setSpacing(11)
        title_row = QHBoxLayout()
        title = QLabel("Entry details")
        title.setObjectName("sectionTitle")
        title_row.addWidget(title)
        title_row.addSpacing(14)
        self.entries_status = QLabel("Load data to calculate entries")
        self.entries_status.setObjectName("hint")
        title_row.addWidget(self.entries_status)
        title_row.addStretch()
        header_left.addLayout(title_row)

        filters = QHBoxLayout()
        filters.addWidget(QLabel("Sector"))
        self.entry_sector_input = QComboBox()
        self.entry_sector_input.setView(QListView())
        self.entry_sector_input.setMinimumWidth(210)
        self.entry_sector_input.setMaxVisibleItems(15)
        self.entry_sector_input.currentTextChanged.connect(self.select_sector_from_entries)
        filters.addWidget(self.entry_sector_input)
        filters.addStretch()
        header_left.addLayout(filters)

        self.entry_window_label = QLabel("Select a sector to see its entries")
        self.entry_window_label.setObjectName("hint")
        header_left.addWidget(self.entry_window_label)
        header_left.addStretch()
        entry_header.addLayout(header_left, 1)

        self.entry_sector_preview = SectorFootprintPreview()
        self.entry_sector_preview.setToolTip(
            "Real sector outline at the selected flight level. "
            "Its colour follows capacity usage for the selected Window."
        )
        entry_header.addWidget(self.entry_sector_preview, 0, Qt.AlignmentFlag.AlignVCenter)

        entry_layout.addLayout(entry_header)

        inspector_hint = QLabel("Double-click a trajectory row to inspect the flight")
        inspector_hint.setObjectName("hint")
        inspector_hint.setAlignment(Qt.AlignmentFlag.AlignRight)
        entry_layout.addWidget(inspector_hint)

        self.entry_table = QTableWidget()
        self.entry_table.setColumnCount(4)
        self.entry_table.setItemDelegate(EntryDetailsSelectionDelegate(self.entry_table))
        self.entry_table.setHorizontalHeaderLabels(
            ["Trajectory", "Entry", "Exit", "Duration (s)"]
        )
        self.entry_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.entry_table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
        self.entry_table.verticalHeader().setVisible(False)
        self.entry_table.setAlternatingRowColors(True)
        self.entry_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.entry_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.entry_table.cellDoubleClicked.connect(
            lambda _row, _col: self.show_flight_inspector()
        )
        entry_layout.addWidget(self.entry_table, 1)
        main_layout.addWidget(entry_panel, 1)
        return page

    def load_data(self) -> None:
        if self.entry_thread is not None:
            return
        self.close_sector_card()
        self.stop_playback()
        self.play_button.setEnabled(False)
        self._data_ready = False
        self.entry_delay_timer.stop()
        required = [key for key, (_, _, is_required) in FILE_TYPES.items() if is_required]
        missing = [key for key in required if key not in self.file_paths]
        if missing:
            QMessageBox.warning(
                self,
                "Missing files",
                "Select the following files:\n\n" + "\n".join(missing),
            )
            return
        self.load_progress.setValue(0)
        self.load_progress_label.setText("Starting...")
        self.load_progress_label.show()
        self.load_progress.show()
        self.set_loading_state(True)
        self.entries = []
        self.entry_index = None
        self.current_sector_name = None
        self.export_entries_button.setEnabled(False)
        self.export_window_button.setEnabled(False)
        self.export_demand_day_button.setEnabled(False)
        self.export_demand_window_button.setEnabled(False)
        self.entry_table.setRowCount(0)
        self.entry_window_label.setText("Waiting for entries...")
        self.entries_status.setText("Loading data...")
        self.entry_calculation_status.setText("Loading data...")
        self.entry_progress.hide()
        self.trajectory_bounds = None
        self.trajectories_by_id = {}
        self._timeline_key = None
        self.hotspot_button.setEnabled(False)
        try:
            self.update_load_progress(5, "Loading ACC filter...")
            acc_filter = None
            if "ACCS" in self.file_paths:
                acc_filter = parse_accs(self.file_paths["ACCS"])
            self.update_load_progress(15, "Loading airblocks...")
            airblocks = parse_are(self.file_paths["ARE"])
            self.update_load_progress(25, "Loading elementary sectors...")
            sector_list = parse_sls(self.file_paths["SLS"])
            self.update_load_progress(35, "Loading collapsed sectors...")
            spc_file = parse_spc(self.file_paths["SPC"])
            self.update_load_progress(45, "Loading configurations...")
            configuration_file = parse_cfg(self.file_paths["CFG"])
            self.update_load_progress(55, "Loading opening scheme...")
            opening_scheme_file = parse_cos(self.file_paths["COS"])
            self.update_load_progress(65, "Building airspace...")
            self.airspace = build_airspace(
                airblocks=airblocks,
                sector_list=sector_list,
                spc_file=spc_file,
                configuration_file=configuration_file,
                opening_scheme_file=opening_scheme_file,
                acc_filter=acc_filter,
            )
            self.update_load_progress(78, "Loading trajectories...")
            self.trajectories = parse_so6(self.file_paths["SO6"])
            self.trajectories_by_id = {
                trajectory.flight_identifier: trajectory
                for trajectory in self.trajectories
            }
            self.update_load_progress(90, "Loading sector capacities...")
            self.capacities, invalid_capacities = read_capacities_from_csv(
                str(self.file_paths["CAPACITY"])
            )
            self.update_load_progress(97, "Preparing overview...")
            self.update_overview(opening_scheme_file, invalid_capacities)
            self.sector_map.set_trajectories(self.trajectories)
            self.show_overview_page()
            # Fit when Overview has a real viewport, not while it is hidden.
            QTimer.singleShot(0, self.sector_map.fit_to_sectors)
            self._data_ready = True
            self.set_data_navigation_visible(True)
            self.start_entry_calculation()
        except Exception as error:
            self.set_loading_state(False)
            self.load_progress_label.setText("Error while loading data")
            QMessageBox.critical(self, "Error loading data", str(error))
    
    def update_overview(self, opening_scheme_file, invalid_capacities: list[dict]) -> None:
        centres = sorted({acc_name for acc_name, _ in self.airspace.configurations})
        self.centre_input.blockSignals(True)
        self.centre_input.clear()
        self.centre_input.addItem("All centres")
        self.centre_input.addItems(centres)
        self.centre_input.blockSignals(False)

        cos_dates = [record.date for record in opening_scheme_file.records]
        self.cos_dates_by_centre = {}
        for period in self.airspace.opening_periods:
            configuration = self.airspace.configurations.get(
                (period.acc_name, period.configuration_name)
            )
            if configuration is None or not configuration.sector_names:
                continue
            days = self.cos_dates_by_centre.setdefault(period.acc_name, set())
            day = period.start.date()
            while datetime.combine(day, datetime.min.time()) < period.end:
                days.add(day)
                day += timedelta(days=1)
        if cos_dates:
            first_day, last_day = min(cos_dates), max(cos_dates)
        elif opening_scheme_file.header is not None:
            first_day = opening_scheme_file.header.airac_start_date
            last_day = opening_scheme_file.header.airac_end_date
        else:
            raise ValueError("COS does not contain a calendar period")

        first_qdate = QDate(first_day.year, first_day.month, first_day.day)
        last_qdate = QDate(last_day.year, last_day.month, last_day.day)
        self.date_input.blockSignals(True)
        self.date_input.setDateRange(first_qdate, last_qdate)

        segment_days = Counter()
        first_segment = None
        last_segment = None
        traffic_starts: list[datetime] = []
        traffic_ends: list[datetime] = []
        for trajectory in self.trajectories:
            for segment in trajectory.segments:
                segment_days[segment.date_begin] += 1
                beginning = datetime.combine(segment.date_begin, segment.time_begin)
                ending = datetime.combine(segment.date_end, segment.time_end)
                if first_segment is None or beginning < first_segment:
                    first_segment = beginning
                if last_segment is None or ending > last_segment:
                    last_segment = ending
                if ending > beginning:
                    traffic_starts.append(beginning)
                    traffic_ends.append(ending)
        self.traffic_start_times = sorted(traffic_starts)
        self.traffic_end_times = sorted(traffic_ends)
        self.trajectory_bounds = (
            (first_segment, last_segment) if first_segment is not None else None
        )
        default_day = (
            segment_days.most_common(1)[0][0] if segment_days else first_day
        )
        if not (first_day <= default_day <= last_day):
            default_day = first_day
        self.date_input.setDate(QDate(default_day.year, default_day.month, default_day.day))
        self.date_input.blockSignals(False)

        self.capacity_by_sector = {
            capacity.sector_name: capacity.hourly_capacity
            for capacity in self.capacities
        }
        tooltip_parts = [
            f"{len(self.airspace.elementary_sectors)} elementary sectors loaded",
            f"{len(self.airspace.collapsed_sectors)} collapsed sectors loaded",
            f"{len(self.trajectories)} trajectories loaded",
        ]
        if self.trajectory_bounds is not None:
            beginning, ending = self.trajectory_bounds
            tooltip_parts.append(
                f"SO6 trajectory coverage: {beginning:%d/%m/%Y %H:%M} – "
                f"{ending:%d/%m/%Y %H:%M}"
            )
        if invalid_capacities:
            tooltip_parts.append(
                f"{len(invalid_capacities)} capacity rows could not be read"
            )
        self.airspace_status.setToolTip("\n".join(tooltip_parts))
        self.refresh_active_sectors()

    def filter_sector_table(self, text: str) -> None:
        query = text.strip().lower()
        for row in range(self.sector_table.rowCount()):
            item = self.sector_table.item(row, 0)
            visible = item is not None and query in item.text().lower()
            self.sector_table.setRowHidden(row, not visible)

    def selected_entry_parameters(self) -> tuple[int, int]:
        return self.minimum_time_input.value(), self.reentry_time_input.value()

    def entry_parameters_changed(self, *args) -> None:
        if not self._data_ready:
            return
        self.stop_playback()
        self.play_button.setEnabled(False)
        self.hotspot_button.setEnabled(False)
        self.entries = []
        self.entry_index = None
        self.export_entries_button.setEnabled(False)
        self.export_window_button.setEnabled(False)
        self.export_demand_day_button.setEnabled(False)
        self.export_demand_window_button.setEnabled(False)
        self.entries_status.setText("Recalculating entries...")
        self.entry_calculation_status.setText("Calculating entries...")
        self.entry_progress.setValue(0)
        self.entry_progress.show()
        self.refresh_entry_counts()
        self.entry_delay_timer.start()

    def start_entry_calculation(self) -> None:
        if not self._data_ready or self.airspace is None:
            return
        if self.entry_thread is not None:
            return
        minimum_time, reentry_time = self.selected_entry_parameters()
        self.set_loading_state(True)
        self.load_progress.setRange(0, 100)
        self.load_progress.setValue(0)
        self.load_progress_label.setText("Calculating trajectory entries... 0%")
        self.entry_calculation_status.setText("Calculating entries...")
        self.entries_status.setText("Calculating entries...")
        self.entry_progress.setValue(0)
        self.entry_progress.show()
        self.entry_thread = EntriesThread(
            self.trajectories, self.airspace, minimum_time, reentry_time, self
        )
        self.entry_thread.progress.connect(self.update_entry_progress)
        self.entry_thread.finished.connect(self.entry_calculation_finished)
        self.entry_thread.start()

    def update_entry_progress(self, value: int) -> None:
        worker = self.entry_thread
        if worker is None or worker.parameters != self.selected_entry_parameters():
            return
        self.entry_progress.setValue(value)
        self.load_progress.setValue(value)
        self.load_progress_label.setText(f"Calculating trajectory entries... {value}%")

    def entry_calculation_finished(self) -> None:
        worker = self.entry_thread
        if worker is None:
            return
        self.entry_thread = None
        worker.deleteLater()
        if worker.parameters != self.selected_entry_parameters():
            self.entry_delay_timer.stop()
            self.start_entry_calculation()
            return
        self.entry_delay_timer.stop()
        if worker.error_message is not None:
            self.entries_failed(worker.error_message)
        else:
            self.entries_calculated(worker.result if worker.result is not None else [])

    def entries_calculated(self, entries: list) -> None:
        self.entries = entries
        self.entry_index = EntryWindowIndex(entries)
        self.play_button.setEnabled(True)
        self.hotspot_button.setEnabled(True)
        self.entry_progress.setValue(100)
        QTimer.singleShot(700, self.hide_completed_entry_progress)
        self.export_entries_button.setEnabled(bool(entries))
        self.export_window_button.setEnabled(True)
        self.export_demand_day_button.setEnabled(True)
        self.export_demand_window_button.setEnabled(True)
        self.load_progress.setRange(0, 100)
        self.update_load_progress(100, f"{len(entries):,} entries calculated")
        self.set_loading_state(False)
        self.entries_status.setText(f"{len(entries):,} total entries")
        self.entry_calculation_status.setText(f"{len(entries):,} entries")

        self.refresh_entry_counts()

    def hide_completed_entry_progress(self) -> None:
        if (
            self.entry_thread is None
            and not self.entry_delay_timer.isActive()
            and self.entry_progress.value() == 100
        ):
            self.entry_progress.hide()

    def entries_failed(self, message: str) -> None:
        self.stop_playback()
        self.play_button.setEnabled(False)
        self.hotspot_button.setEnabled(False)
        self.entry_progress.hide()
        self.load_progress.setRange(0, 100)
        self.load_progress_label.setText("Entry calculation failed")
        self.set_loading_state(False)
        self.entry_window_label.setText("Could not calculate entries")
        self.entries_status.setText("Entry calculation failed")
        self.entry_calculation_status.setText("Entry calculation failed")
        QMessageBox.critical(self, "Entry calculation", message)

    def show_entry_action_information(self, title: str, explanation: str) -> None:
        dialog = QDialog(self)
        dialog.setObjectName("entryActionHelpDialog")
        dialog.setWindowTitle(title)
        dialog.setModal(True)
        dialog.setStyleSheet(styles.ENTRY_HELP_DIALOG_QSS)

        content = QVBoxLayout(dialog)
        content.setContentsMargins(22, 20, 22, 18)
        content.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(10)
        icon = QLabel("i")
        icon.setObjectName("actionHelpIcon")
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setFixedSize(26, 26)
        header.addWidget(icon)
        heading = QLabel(title)
        heading.setObjectName("actionHelpTitle")
        header.addWidget(heading)
        header.addStretch()
        content.addLayout(header)

        description = QLabel(explanation)
        description.setObjectName("actionHelpBody")
        description.setTextFormat(Qt.TextFormat.PlainText)
        description.setWordWrap(True)
        description.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        description.setFixedWidth(524)
        content.addWidget(description)

        actions = QHBoxLayout()
        actions.addStretch()
        close_button = QPushButton("Close")
        close_button.setObjectName("actionHelpClose")
        close_button.setDefault(True)
        close_button.clicked.connect(dialog.accept)
        actions.addWidget(close_button)
        content.addLayout(actions)

        dialog.setFixedWidth(568)
        dialog.adjustSize()
        dialog.exec()

    def _demand_export_rows(self, daily: bool):
        moment = self.selected_datetime()
        centre = self.centre_input.currentText()
        sample_times = (
            daily_sample_times(moment.date(), self.step_input.value())
            if daily else [moment]
        )
        return collect_overview_demand_rows(
            self.airspace, self.entry_index, self.capacity_by_sector,
            sample_times, self.window_input.value(),
            centre=None if centre == "All centres" else centre,
            flight_level=self.flight_level_input.value(),
        )

    def _export_demand(self, daily: bool) -> None:
        if self.airspace is None or self.entry_index is None:
            return
        moment = self.selected_datetime()
        centre_name = self.centre_input.currentText()
        centre = "all_centres" if centre_name == "All centres" else centre_name
        centre = "".join(c if c.isalnum() or c in "-_" else "_" for c in centre)
        if daily:
            suggested = (
                f"demand_day_{moment:%Y%m%d}_window{self.window_input.value()}min_"
                f"step{self.step_input.value()}min_FL{self.flight_level_input.value()}_"
                f"{centre}.csv"
            )
        else:
            suggested = (
                f"demand_window_{moment:%Y%m%d_%H%M}_"
                f"{self.window_input.value()}min_FL{self.flight_level_input.value()}_"
                f"{centre}.csv"
            )
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export sector demand", suggested, "CSV files (*.csv)"
        )
        if not filename:
            return
        try:
            rows = self._demand_export_rows(daily)
            export_overview_demand_csv(rows, filename)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Export sector demand", str(error))
            return
        self.export_result_status.setText(
            f"Saved {len(rows):,} sector demand rows to {Path(filename).name}"
        )

    def export_daily_demand(self) -> None:
        self._export_demand(daily=True)

    def export_window_demand(self) -> None:
        self._export_demand(daily=False)

    def export_all_entries(self) -> None:
        if self.entry_index is None:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export entries", "entry_results_with_date.csv", "CSV files (*.csv)"
        )
        if not filename:
            return
        try:
            export_entries_csv(self.entries, filename, include_date=True)
            self.export_result_status.setText(
                f"Saved {len(self.entries):,} entries to {Path(filename).name}"
            )
        except OSError as error:
            QMessageBox.critical(self, "Export entries", str(error))

    def export_window_entries(self) -> None:
        if self.entry_index is None:
            return

        start, end = self.window_bounds()
        window_entries = [
            entry for entry in self.entries
            if start <= entry.entry_time < end
        ]

        suggested_name = (
            f"entries_{start:%Y%m%d_%H%M}_"
            f"{self.window_input.value()}min.csv"
        )
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export entries for selected window", suggested_name,
            "CSV files (*.csv)",
        )
        if not filename:
            return
        try:
            export_entries_csv(window_entries, filename, include_date=True)
            self.export_result_status.setText(
                f"Saved {len(window_entries):,} entries to {Path(filename).name}"
            )
        except OSError as error:
            QMessageBox.critical(self, "Export entries", str(error))

    def window_bounds(self) -> tuple[datetime, datetime]:
        start = self.selected_datetime()
        return start, start + timedelta(minutes=self.window_input.value())

    def has_so6_traffic(self, start: datetime, end: datetime) -> bool:
        if end <= start:
            return False
        begun = bisect_left(self.traffic_start_times, end)
        finished = bisect_right(self.traffic_end_times, start)
        return begun > finished

    def window_capacity(self, sector_name: str) -> float | None:
        hourly_capacity = self.capacity_by_sector.get(sector_name)
        if hourly_capacity is None:
            return None
        return scaled_capacity(hourly_capacity, self.window_input.value())

    def refresh_entry_counts(self, *args) -> None:
        if not hasattr(self, "sector_table"):
            return
        start, end = self.window_bounds()
        for row in range(self.sector_table.rowCount()):
            item = self.sector_table.item(row, 0)
            if item is None:
                continue
            count = None
            if self.entry_index is not None:
                hourly_capacity = self.capacity_by_sector.get(item.text())
                if hourly_capacity is not None:
                    demand = self.entry_index.demand_for_window(
                        item.text(), start, end, hourly_capacity
                    )
                    count = demand.demand
                else:
                    count = self.entry_index.count(item.text(), start, end)
            self.sector_table.setItem(
                row, 1, centered_table_item("-" if count is None else str(count))
            )
            
            capacity = self.window_capacity(item.text())
            self.sector_table.setItem(
                row, 2, centered_table_item(format_capacity(capacity))
            )
        
        self.sector_map.set_sector_overlays_visible(True)
        self.update_overview_empty_message()
        self.update_sector_status_colors()
        self.update_selected_sector()

    def update_sector_status_colors(self) -> None:
        statuses: dict[str, str] = {}
        start, end = self.window_bounds()

        for row in range(self.sector_table.rowCount()):
            sector_item = self.sector_table.item(row, 0)
            entries_item = self.sector_table.item(row, 1)
            if sector_item is None:
                continue

            sector_name = sector_item.text()
            status = None
            if entries_item is not None and self.entry_index is not None:
                hourly_capacity = self.capacity_by_sector.get(sector_name)
                if hourly_capacity is not None and hourly_capacity > 0:
                    demand = self.entry_index.demand_for_window(
                        sector_name, start, end, hourly_capacity
                    )
                    utilisation = (
                        demand.demand / demand.capacity
                        if demand.capacity > 0
                        else 0.0
                    )
                    if utilisation > 1.0:
                        status = "overloaded"
                    elif utilisation >= 0.80:
                        status = "warning"

            if status is not None:
                statuses[sector_name] = status

            selected = bool(
                self.sector_table.item(row, 0)
                and self.sector_table.item(row, 0).isSelected()
            )
            text_color = {
                "warning": "#ea8a00",
                "overloaded": "#b91c1c",
            }.get(status, "#111111")
            for column in range(self.sector_table.columnCount()):
                item = self.sector_table.item(row, column)
                if item is None:
                    continue
                item.setBackground(QBrush(QColor("#ffffff")))
                item.setForeground(QBrush(QColor(text_color)))
                font = item.font()
                font.setBold(selected)
                item.setFont(font)

        self.sector_map.set_sector_statuses(statuses)

    def update_selected_sector(self) -> None:
        selected = self.sector_table.selectedItems()
        if not selected:
            if self._refreshing_sectors:
                return
            self.close_sector_card()
            self.current_sector_name = None
            self.sector_map.highlight_sector(None)
            self.entry_table.setRowCount(0)
            self.entry_window_label.setText("Select a sector to view its entries")
            self.entry_sector_input.blockSignals(True)
            self.entry_sector_input.setCurrentIndex(-1)
            self.entry_sector_input.blockSignals(False)
            self.update_sector_status_colors()
            self.update_entry_sector_preview(None)
            start, end = self.window_bounds()
            self.sector_map.show_entries(None, [], start, end)
            return

        row = selected[0].row()
        sector = self.sector_table.item(row, 0).text()
        self.current_sector_name = sector
        self.entry_sector_input.blockSignals(True)
        self.entry_sector_input.setCurrentText(sector)
        self.entry_sector_input.blockSignals(False)
        start, end = self.window_bounds()
        sector_entries = (
            self.entry_index.for_sector(sector, start, end)
            if self.entry_index is not None else []
        )
        self.sector_map.highlight_sector(sector)
        self.update_sector_status_colors()
        self.update_entry_sector_preview(sector)
        if self.entry_index is None:
            window_description = "Calculating entries for the selected parameters..."
        else:
            window_description = (
                f"{start:%d/%m/%Y %H:%M} – {end:%d/%m/%Y %H:%M}   ·   "
                f"{len(sector_entries)} entries in {sector}"
            )
        if (self.trajectory_bounds is not None and
                (end <= self.trajectory_bounds[0] or
                 start > self.trajectory_bounds[1])):
            window_description += "  ·  No SO6 traffic for this period"
        self.entry_window_label.setText(window_description)
        self.entry_table.setRowCount(len(sector_entries))
        for row, entry in enumerate(sector_entries):
            values = (
                str(entry.flight_identifier),
                entry.entry_time.strftime("%H:%M:%S"),
                entry.exit_time.strftime("%H:%M:%S"),
                f"{entry.duration_seconds:.0f}",
            )
            for col, value in enumerate(values):
                cell = centered_table_item(value)
                if col == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, entry)
                if col in (1, 2):
                    moment = entry.entry_time if col == 1 else entry.exit_time
                    cell.setToolTip(moment.strftime("%Y-%m-%d %H:%M:%S"))
                self.entry_table.setItem(row, col, cell)
        if not self.sector_card.isHidden():
            self.update_sector_card()
        self.sector_map.show_entries(sector, sector_entries, start, end)

    def show_flight_inspector(self) -> None:
        row = self.entry_table.currentRow()
        if row < 0:
            return
        item = self.entry_table.item(row, 0)
        entry = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if entry is None or self.airspace is None:
            return
        trajectory = self.trajectories_by_id.get(entry.flight_identifier)
        if trajectory is None:
            QMessageBox.information(self, "Flight Inspector", "SO6 trajectory not found")
            return
        sector = self.airspace.operational_sector(entry.sector_name)
        exit_assessment = classify_exit_reason(entry, trajectory, sector, self.airspace)
        dialog = FlightInspectorDialog(
            entry, trajectory, sector, SectorMapView, exit_assessment, self
        )
        dialog.exec()

    def show_hotspot_explorer(self) -> None:
        if self.entry_index is None or self.airspace is None:
            return
        day = self.date_input.date().toPython()
        centre = self.centre_input.currentText()
        hotspots = find_daily_hotspots(
            self.airspace, self.entry_index, self.capacity_by_sector,
            day, self.window_input.value(), self.step_input.value(),
            centre=None if centre == "All centres" else centre,
            flight_level=self.flight_level_input.value(),
            limit=100,
        )
        dialog = HotspotExplorerDialog(hotspots, self)
        dialog.hotspot_selected.connect(self.jump_to_hotspot)
        dialog.exec()

    def jump_to_hotspot(self, sector_name: str, start: datetime) -> None:
        self.stop_playback()
        self.date_input.setDate(QDate(start.year, start.month, start.day))
        self.set_exact_time(start.hour * 60 + start.minute)
        self.select_sector_from_map(sector_name)
        self.show_overview_page()

    def set_exact_time(self, minute: int) -> None:
        self._allow_exact_time = True
        try:
            if self.time_slider.value() == minute:
                self.update_time(minute)
            else:
                self.time_slider.setValue(minute)
        finally:
            self._allow_exact_time = False

    def jump_to_configuration_change(self, minute: int) -> None:
        self.stop_playback()
        self.set_exact_time(minute)

    def update_configuration_timeline(self) -> None:
        if self.airspace is None:
            return
        day = self.date_input.date().toPython()
        centre = self.centre_input.currentText()
        flight_level = self.flight_level_input.value()
        key = (day, centre, flight_level)
        if self._timeline_key == key:
            return
        self._timeline_key = key
        changes = configuration_changes(
            self.airspace, day,
            centre=None if centre == "All centres" else centre,
            flight_level=flight_level,
        )
        self.configuration_timeline.set_changes(changes)
        marker_count = len({change.minute for change in changes})
        self.config_marker_label.setText(
            f"Configuration changes · FL{flight_level} ({marker_count})"
        )
        self.config_marker_label.setToolTip(
            f"{len(changes)} relevant COS/CFG transitions at "
            f"{marker_count} distinct times for FL{flight_level}. "
            "Only transitions changing sectors visible at this level and "
            "the selected Centre are shown. Window, Step and entry "
            "detector parameters do not alter COS events."
        )

    def eventFilter(self, watched, event) -> bool:
        if (
            watched is getattr(self, "_sector_map_viewport", None)
            and event.type() == QEvent.Type.Resize
        ):
            self.schedule_sector_card_position()
        return super().eventFilter(watched, event)

    def schedule_sector_card_position(self) -> None:
        if hasattr(self, "sector_card") and not self.sector_card.isHidden():
            self._card_reposition_timer.start()

    def on_section_expanded_changed(self, expanded: bool) -> None:
        if not hasattr(self, "sector_card") or self.sector_card.isHidden():
            return
        if expanded:
            self.sector_card.lower()
        else:
            self.sector_card.raise_()
            self.schedule_sector_card_position()

    def position_sector_card(self) -> None:
        if self.sector_card.isHidden():
            return
        if self.sector_map.is_section_expanded():
            self.sector_card.lower()
            return
        viewport = self.sector_map.viewport()
        margin = 14
        left, top = 0, 0
        width, height = viewport.width(), viewport.height()
        if self.sector_map.is_3d():
            canvas = self.sector_map.map_3d.canvas
            if canvas.isVisible():
                origin = canvas.mapTo(viewport, QPoint(0, 0))
                left, top = origin.x(), origin.y()
                width, height = canvas.width(), canvas.height()

        max_height = max(1, height - 2 * margin)
        preferred_height = self.sector_card.preferred_height()
        if max_height >= preferred_height:
            if self.sector_card.maximumHeight() != 16777215:
                self.sector_card.setMaximumHeight(16777215)
                self.sector_card.adjustSize()
        else:
            if self.sector_card.maximumHeight() != max_height:
                self.sector_card.setMaximumHeight(max_height)
                self.sector_card.adjustSize()
        x = max(left, left + width - self.sector_card.width() - margin)
        y = max(top, top + height - self.sector_card.height() - margin)
        x = min(x, left + width - self.sector_card.width())
        y = min(y, top + height - self.sector_card.height())
        self.sector_card.move(x, y)
        self.sector_card.raise_()

    def close_sector_card(self) -> None:
        self.sector_card.hide()
        self._card_focus_scene_pos = None
        self.sector_map.set_card_reserved_space(0)

    def update_sector_card(self) -> None:
        name = self.current_sector_name
        if not name:
            self.close_sector_card()
            return
        start, end = self.window_bounds()
        count = (
            self.entry_index.count(name, start, end)
            if self.entry_index is not None else None
        )
        day_values = []
        if self.entry_index is not None:
            selected_date = self.date_input.date()
            day_start = datetime(selected_date.year(), selected_date.month(), selected_date.day())
            step = self.step_input.value()
            window_minutes = self.window_input.value()
            for minute in range(0, 1440, step):
                point_start = day_start + timedelta(minutes=minute)
                point_end = point_start + timedelta(minutes=window_minutes)
                day_values.append((minute, self.entry_index.count(name, point_start, point_end)))
            day_values.append((1440, 0))
        self.sector_card.set_sector_data(
            name=name,
            flight_level=self.flight_level_input.value(),
            window_minutes=self.window_input.value(),
            entries=count,
            capacity=self.window_capacity(name),
            day_values=day_values,
        )
        self.position_sector_card()

    def show_sector_card_from_table(self, row: int, _column: int) -> None:
        item = self.sector_table.item(row, 0)
        if item is not None:
            self._card_focus_scene_pos = None
            self.show_sector_card(item.text())

    def show_sector_card_from_map(self, sector_name: str) -> None:
        self._card_focus_scene_pos = self.sector_map.last_click_scene_pos
        self.select_sector_from_map(sector_name)
        if self.current_sector_name == sector_name:
            self.show_sector_card(sector_name)

    def show_sector_card(self, sector_name: str) -> None:
        if self.current_sector_name != sector_name:
            self.select_sector_from_map(sector_name)
        if self.current_sector_name != sector_name:
            return
        self.update_sector_card()
        self.sector_card.setMaximumHeight(16777215)
        self.sector_card.adjustSize()
        self.sector_card.show()
        self.position_sector_card()
        self.sector_map.set_card_reserved_space(self.sector_card.width() + 36)

    def open_card_entry_details(self) -> None:
        self.close_sector_card()
        self.show_entries_page()

    def select_sector_from_entries(self, sector_name: str) -> None:
        if sector_name:
            self.select_sector_from_map(sector_name)

    def select_sector_from_map(self, sector_name: str) -> None:
        for row in range(self.sector_table.rowCount()):
            item = self.sector_table.item(row, 0)
            if item is not None and item.text() == sector_name:
                if self.sector_table.isRowHidden(row):
                    self.sector_search.clear()
                self.sector_table.selectRow(row)
                self.sector_table.scrollToItem(item)
                return

    def _active_sectors_any_level(self) -> list:
        if self.airspace is None:
            return []
        centre = self.centre_input.currentText()
        acc_name = None if centre == "All centres" else centre
        return self.airspace.active_sectors(self.selected_datetime(), acc_name)

    def selected_datetime(self) -> datetime:
        selected_date = self.date_input.date()
        minutes = self.time_slider.value()
        return datetime(
            selected_date.year(),
            selected_date.month(),
            selected_date.day(),
            minutes // 60,
            minutes % 60,
        )

    def map_reference_sectors(self, moment: datetime, acc_name: str | None, flight_level: int):
        if self.airspace is None:
            return []
        periods = [
            period for period in self.airspace.opening_periods
            if acc_name is None or period.acc_name == acc_name
        ]
        periods.sort(key=lambda period: (
            0 if period.contains(moment) else min(
                abs((period.start - moment).total_seconds()),
                abs((period.end - moment).total_seconds()),
            )
        ))
        for period in periods:
            configuration = self.airspace.configurations.get(
                (period.acc_name, period.configuration_name)
            )
            if configuration is None:
                continue
            reference = []
            for name in configuration.sector_names:
                sector = self.airspace.operational_sector(name)
                if sector is not None and any(
                    volume.contains_level(flight_level)
                    for volume in sector.volumes
                ):
                    reference.append(sector)
            if reference:
                return reference
        return []

    def update_overview_empty_message(self) -> None:
        if self.airspace is None:
            return
        moment = self.selected_datetime()
        centre = self.centre_input.currentText()
        acc_name = None if centre == "All centres" else centre
        flight_level = self.flight_level_input.value()
        day = moment.date()
        if acc_name is None:
            has_sectors_on_day = any(
                day in days for days in self.cos_dates_by_centre.values()
            )
        else:
            has_sectors_on_day = day in self.cos_dates_by_centre.get(acc_name, set())

        if not has_sectors_on_day:
            notice = "No sectors available on this date"
        else:
            if not self._active_sector_count:
                notice = f"No active sectors at {moment:%H:%M} on this date"
            elif self.sector_table.rowCount() == 0:
                notice = f"No sectors available at FL{flight_level}"
            else:
                day_start = datetime.combine(day, datetime.min.time())
                if not self.has_so6_traffic(day_start, day_start + timedelta(days=1)):
                    notice = "Sectors are available, but there is no SO6 traffic on this date"
                elif not self.has_so6_traffic(*self.window_bounds()):
                    notice = "SO6 traffic exists on this date, but not in the selected time window"
                else:
                    notice = None
        self.sector_map.set_empty_message(notice)

    def refresh_active_sectors(self, *args) -> None:
        if self.airspace is None:
            return
        pinned_sector = (
            self.current_sector_name
            if not self.sector_card.isHidden() else None
        )
        self._refreshing_sectors = True
        moment = self.selected_datetime()
        self.update_configuration_timeline()
        selected_centre = self.centre_input.currentText()
        acc_name = None if selected_centre == "All centres" else selected_centre
        flight_level = self.flight_level_input.value()
        active_sectors = self.airspace.active_sectors(moment, acc_name)
        self._active_sector_count = len(active_sectors)
        visible_sectors = [
            sector
            for sector in active_sectors
            if any(
                volume.contains_level(flight_level)
                for volume in getattr(sector, "volumes", [])
            )
        ]
        visible_sectors.sort(key=lambda sector: sector.name)
        self.sector_table.blockSignals(True)
        self.sector_table.clearSelection()
        self.sector_table.setRowCount(len(visible_sectors))
        for row, sector in enumerate(visible_sectors):
            capacity = self.window_capacity(sector.name)
            self.sector_table.setItem(row, 0, centered_table_item(sector.name))
            self.sector_table.setItem(row, 1, centered_table_item("-"))
            self.sector_table.setItem(
                row,
                2,
                centered_table_item(format_capacity(capacity)),
            )
        self.sector_table.blockSignals(False)
        self.entry_sector_input.blockSignals(True)
        self.entry_sector_input.clear()
        self.entry_sector_input.addItems([sector.name for sector in visible_sectors])
        self.entry_sector_input.setCurrentIndex(-1)
        self.entry_sector_input.blockSignals(False)
        self.filter_sector_table(self.sector_search.text())
        reference_sectors = None
        if not visible_sectors and self.sector_map.map_rect.isEmpty():
            reference_sectors = self.map_reference_sectors(moment, acc_name, flight_level)

        selected_day = moment.date()
        if acc_name is None:
            has_cos_records_for_day = any(
                selected_day in dates
                for dates in self.cos_dates_by_centre.values()
            )
        else:
            has_cos_records_for_day = selected_day in self.cos_dates_by_centre.get(acc_name, set())
        self.sector_map.set_sectors(
            visible_sectors, flight_level, reference_sectors,
            no_sectors_on_day=not has_cos_records_for_day,
        )
        self.map_level_label.setText(f"FL{flight_level}")
        self.refresh_entry_counts()
        self._refreshing_sectors = False
        self._card_focus_scene_pos = None
        if pinned_sector and any(sector.name == pinned_sector for sector in visible_sectors):
            self.select_sector_from_map(pinned_sector)
        else:
            self.sector_table.clearSelection()
            self.current_sector_name = None
            self.close_sector_card()
            self.update_selected_sector()
        if self.pages.currentWidget() is self.entries_page:
            self.ensure_entries_sector_selected()
        if acc_name is None:
            active_centres = {
                period.acc_name
                for period in self.airspace.opening_periods
                if period.contains(moment)
            }
            self.airspace_status.setText(
                f"{len(visible_sectors)} sectors at FL{flight_level} · "
                f"{len(active_centres)} active centres · "
                f"{len(self.trajectories)} trajectories"
            )
        else:
            configuration = self.airspace.active_configuration(acc_name, moment)
            if configuration is None:
                self.airspace_status.setText(
                    f"No active configuration for {acc_name} at "
                    f"{moment:%H:%M}"
                )
            else:
                self.airspace_status.setText(
                    f"{len(visible_sectors)} sectors at FL{flight_level} · "
                    f"configuration {configuration.name} · "
                    f"{len(self.trajectories)} trajectories"
                )

    def update_timeline_step(self, step: int) -> None:
        self.time_slider.setSingleStep(step)
        self.time_slider.setPageStep(step)
        current = self.time_slider.value()
        snapped = round(current / step) * step
        snapped = max(0, min(24 * 60 - 1, snapped))
        if snapped != current:
            self.time_slider.setValue(snapped)
        else:
            self.update_time(current)

    def toggle_playback(self) -> None:
        if self.playback_timer.isActive():
            self.stop_playback()
            return
        if not self._data_ready or self.entry_index is None:
            return
        step = self.step_input.value()
        last_time = (self.time_slider.maximum() // step) * step
        if self.time_slider.value() >= last_time:
            self.time_slider.setValue(0)
        self.playback_timer.start()
        self.play_button.setText("⏸ Pause")
        self.sector_map.set_playback(self.playback_timer.interval())

    def stop_playback(self) -> None:
        self.playback_timer.stop()
        if hasattr(self, "play_button"):
            self.play_button.setText("▶ Play")
        if hasattr(self, "sector_map"):
            self.sector_map.set_playback(0)

    def advance_playback(self) -> None:
        step = self.step_input.value()
        current = self.time_slider.value()
        last_time = (self.time_slider.maximum() // step) * step
        if current >= last_time:
            self.time_slider.setValue(0)
        else:
            self.time_slider.setValue(min(current + step, last_time))

    def change_time(self, direction: int) -> None:
        step = self.step_input.value()
        value = self.time_slider.value() + direction * step
        value = max(0, min(24 * 60 - 1, value))
        self.time_slider.setValue(value)

    def update_time(self, minutes: int) -> None:
        step = self.step_input.value()
        snapped = round(minutes / step) * step
        snapped = max(0, min(24 * 60 - 1, snapped))
        if snapped != minutes and not self._allow_exact_time:
            self.time_slider.blockSignals(True)
            self.time_slider.setValue(snapped)
            self.time_slider.blockSignals(False)
            minutes = snapped
        hours = minutes // 60
        mins = minutes % 60
        self.time_label.setText(f"{hours:02d}:{mins:02d}")
        self.refresh_active_sectors()

    def closeEvent(self, event) -> None:
        if getattr(self, "_close_in_progress", False):
            super().closeEvent(event)
            return
        self._close_in_progress = True
        self.stop_playback()
        self.entry_delay_timer.stop()
        self._card_reposition_timer.stop()
        if self.entry_thread is not None and self.entry_thread.isRunning():
            self.entry_thread.wait()
        if hasattr(self, "sector_map"):
            self.sector_map.shutdown()
        super().closeEvent(event)
        if event.isAccepted():
            QTimer.singleShot(0, self._finish_shutdown_after_close)
        else:
            self._close_in_progress = False

    def _finish_shutdown_after_close(self) -> None:
        try:
            if hasattr(self, "sector_map"):
                self.sector_map.dispose_after_close()
        finally:
            app = QApplication.instance()
            if app is not None:
                QTimer.singleShot(0, app.quit)

    def _apply_windows_arrow_compatibility(self) -> None:
        for widget in self.findChildren(QComboBox):
            style = QStyleFactory.create("Fusion")
            if style is not None:
                widget.setStyle(style)

        english_locale = QLocale(QLocale.Language.English, QLocale.Country.UnitedStates)
        for widget in self.findChildren(QDateEdit):
            style = QStyleFactory.create("Fusion")
            if style is not None:
                widget.setStyle(style)
            widget.setLocale(english_locale)
            calendar = widget.calendarWidget()
            if calendar is not None:
                calendar.setLocale(english_locale)

        for widget in self.findChildren(QSpinBox):
            base_style = QStyleFactory.create("Fusion")
            if base_style is not None:
                widget.setStyle(TriangleArrowStyle(base_style))

            if isinstance(widget, CleanSpinBox):
                editor = widget.lineEdit()
                if editor is not None:
                    caret_style = NoCaretLineEditStyle(editor.style().name())
                    caret_style.setParent(editor)
                    editor.setStyle(caret_style)
                continue

            def clear_value_selection(_value, spinbox=widget):
                def clear():
                    line_edit = spinbox.lineEdit()
                    if line_edit is not None and line_edit.hasSelectedText():
                        line_edit.deselect()
                QTimer.singleShot(0, clear)

            widget.valueChanged.connect(clear_value_selection)

    def apply_style(self) -> None:
        self.setStyleSheet(
            styles.MAIN_WINDOW_QSS
        )