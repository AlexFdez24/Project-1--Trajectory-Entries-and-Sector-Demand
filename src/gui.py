from datetime import datetime
from math import atan, exp, log, pi, radians, tan
from pathlib import Path
from PySide6.QtCore import QDate, QPointF, QRectF, QUrl, Signal, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkProxy, QNetworkRequest
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFrame,
    QGraphicsItem,
    QGraphicsPolygonItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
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
    QSlider,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from shapely.ops import unary_union
from src.services.airspace_builder import build_airspace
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
class SectorMapView(QGraphicsView):
    sector_clicked = Signal(str)
    TILE_SIZE = 256
    TILE_ZOOM = 6
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.map_scene = QGraphicsScene(self)
        self.setScene(self.map_scene)
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setBackgroundBrush(QBrush(QColor("#b8c8b0")))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.sector_items: dict[str, list[QGraphicsPolygonItem]] = {}
        self.sector_labels: dict[str, QGraphicsSimpleTextItem] = {}
        self.label_positions: dict[str, QPointF] = {}
        self.selected_sector: str | None = None
        self.map_rect = QRectF()
        self.zoom_level = 0
        self.tile_cache: dict[tuple[int, int, int], QPixmap] = {}
        self.tile_items = {}
        self.pending_tiles = {}
        self.network = QNetworkAccessManager(self)
        self.network.setProxy(
            QNetworkProxy(QNetworkProxy.ProxyType.NoProxy)
        )
        self.horizontalScrollBar().valueChanged.connect(
            lambda _: self.load_visible_tiles()
        )
        self.verticalScrollBar().valueChanged.connect(
            lambda _: self.load_visible_tiles()
        )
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
    def normal_pen(self) -> QPen:
        pen = QPen(QColor("#365b78"))
        pen.setWidthF(1.15)
        pen.setCosmetic(True)
        return pen
    def selected_pen(self) -> QPen:
        pen = QPen(QColor("#064ea8"))
        pen.setWidthF(2.5)
        pen.setCosmetic(True)
        return pen
    def normal_brush(self) -> QBrush:
        color = QColor("#8db7d6")
        color.setAlpha(72)
        return QBrush(color)
    def selected_brush(self) -> QBrush:
        color = QColor("#2f7fc1")
        color.setAlpha(145)
        return QBrush(color)
    def set_sectors(self, sectors, flight_level: int) -> None:
        self.map_scene.clear()
        self.tile_items = {}
        self.pending_tiles = {}
        self.sector_items = {}
        self.sector_labels = {}
        self.label_positions = {}
        self.selected_sector = None
        sector_geometries = []
        bounds = []
        for sector in sectors:
            geometry = self.geometry_at_level(sector, flight_level)
            if geometry is None or getattr(geometry, "is_empty", True):
                continue
            sector_geometries.append((sector, geometry))
            try:
                min_lon, min_lat, max_lon, max_lat = geometry.bounds
                p1 = self.world_point(min_lon, min_lat)
                p2 = self.world_point(max_lon, max_lat)
                bounds.append(
                    (
                        min(p1.x(), p2.x()),
                        min(p1.y(), p2.y()),
                        max(p1.x(), p2.x()),
                        max(p1.y(), p2.y()),
                    )
                )
            except Exception:
                pass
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
            world_size = self.TILE_SIZE * (2 ** self.TILE_ZOOM)
            self.map_scene.setSceneRect(QRectF(0, 0, world_size, world_size))
            self.load_background_tiles(self.map_rect)
        else:
            self.map_rect = QRectF()
            self.map_scene.setSceneRect(QRectF(-1, -1, 2, 2))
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
                item.setBrush(self.normal_brush())
                item.setZValue(10)
                self.map_scene.addItem(item)
                self.sector_items.setdefault(sector.name, []).append(item)
            try:
                point = geometry.representative_point()
                position = self.world_point(point.x, point.y)
                self.label_positions[sector.name] = position
                label_candidates.append((float(geometry.area), sector.name, position))
            except Exception:
                pass
        label_candidates.sort(reverse=True)
        label_limit = 42 if len(label_candidates) <= 55 else 30
        for _, sector_name, position in label_candidates[:label_limit]:
            label = QGraphicsSimpleTextItem(sector_name)
            font = QFont("Arial", 7)
            font.setWeight(QFont.Weight.DemiBold)
            label.setFont(font)
            label.setBrush(QBrush(QColor("#17324a")))
            label.setFlag(
                QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations,
                True,
            )
            label.setPos(position)
            label.setZValue(20)
            self.map_scene.addItem(label)
            self.sector_labels[sector_name] = label
        if bounds:
            # Automatically fit the view to the sectors currently displayed.
            # This is the same view obtained by pressing the Fit button.
            self.fit_to_sectors()
    def load_background_tiles(self, rect: QRectF) -> None:
        z = self.TILE_ZOOM
        max_tile = (2 ** z) - 1
        x0 = max(0, int(rect.left() // self.TILE_SIZE) - 1)
        x1 = min(max_tile, int(rect.right() // self.TILE_SIZE) + 1)
        y0 = max(0, int(rect.top() // self.TILE_SIZE) - 1)
        y1 = min(max_tile, int(rect.bottom() // self.TILE_SIZE) + 1)
        tile_count = (x1 - x0 + 1) * (y1 - y0 + 1)
        if tile_count > 420:
            return
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                self.add_tile(z, x, y)
    def load_visible_tiles(self) -> None:
        if self.viewport().width() <= 0 or self.viewport().height() <= 0:
            return
        visible = self.mapToScene(self.viewport().rect()).boundingRect()
        self.load_background_tiles(visible)
    def add_tile(self, z: int, x: int, y: int) -> None:
        key = (z, x, y)
        if key in self.tile_cache:
            self.place_tile(key, self.tile_cache[key])
            return
        if key in self.pending_tiles.values():
            return
        if key in self.pending_tiles.values():
            return
        url = QUrl(
            f"https://server.arcgisonline.com/ArcGIS/rest/services/"
            f"World_Physical_Map/MapServer/tile/{z}/{y}/{x}"
        )
        request = QNetworkRequest(url)
        request.setRawHeader(
            b"User-Agent",
            b"PGTA-Trajectory-Sector-Demand/1.0",
        )
        reply = self.network.get(request)
        self.pending_tiles[reply] = key
        reply.finished.connect(lambda r=reply: self.tile_finished(r))
    def tile_finished(self, reply) -> None:
        key = self.pending_tiles.pop(reply, None)
        if key is None:
            reply.deleteLater()
            return
        data = reply.readAll()
        pixmap = QPixmap()
        if pixmap.loadFromData(bytes(data)):
            self.tile_cache[key] = pixmap
            self.place_tile(key, pixmap)
        reply.deleteLater()
    def place_tile(self, key, pixmap: QPixmap) -> None:
        if key in self.tile_items:
            return
        z, x, y = key
        if z != self.TILE_ZOOM:
            return
        item = self.map_scene.addPixmap(pixmap)
        item.setPos(x * self.TILE_SIZE, y * self.TILE_SIZE)
        item.setOpacity(1.0)
        item.setZValue(-100)
        self.tile_items[key] = item
    def ensure_selected_label(self, sector_name: str) -> None:
        if sector_name in self.sector_labels:
            return
        position = self.label_positions.get(sector_name)
        if position is None:
            return
        label = QGraphicsSimpleTextItem(sector_name)
        font = QFont("Arial", 8)
        font.setBold(True)
        label.setFont(font)
        label.setBrush(QBrush(QColor("#063f78")))
        label.setFlag(
            QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations,
            True,
        )
        label.setPos(position)
        label.setZValue(25)
        self.map_scene.addItem(label)
        self.sector_labels[sector_name] = label
    def highlight_sector(self, sector_name: str | None) -> None:
        self.selected_sector = sector_name
        if sector_name:
            self.ensure_selected_label(sector_name)
        for name, items in self.sector_items.items():
            selected = name == sector_name
            for item in items:
                item.setPen(self.selected_pen() if selected else self.normal_pen())
                item.setBrush(self.selected_brush() if selected else self.normal_brush())
                item.setZValue(12 if selected else 10)
        for name, label in self.sector_labels.items():
            font = label.font()
            font.setBold(name == sector_name)
            label.setFont(font)
            label.setBrush(
                QBrush(QColor("#063f78" if name == sector_name else "#17324a"))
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
        self.load_visible_tiles()
    def fit_to_sectors(self) -> None:
        if self.map_rect.isNull() or self.map_rect.isEmpty():
            return
        self.resetTransform()
        self.fitInView(self.map_rect, Qt.AspectRatioMode.KeepAspectRatio)
        self.zoom_level = 0
        self.load_visible_tiles()
        self.load_visible_tiles()
    def zoom_in(self) -> None:
        if self.zoom_level < 12:
            self.scale(1.18, 1.18)
            self.zoom_level += 1
            self.load_visible_tiles()
    def zoom_out(self) -> None:
        if self.zoom_level > -4:
            self.scale(1 / 1.18, 1 / 1.18)
            self.zoom_level -= 1
            self.load_visible_tiles()
    def wheelEvent(self, event) -> None:
        if event.angleDelta().y() > 0:
            self.zoom_in()
        else:
            self.zoom_out()
        event.accept()
    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.load_visible_tiles()
class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.airspace = None
        self.trajectories = []
        self.capacities = []
        self.capacity_by_sector: dict[str, int] = {}
        self.file_paths: dict[str, Path] = {}
        self.file_inputs: dict[str, QLineEdit] = {}
        self.file_requirement_labels: dict[str, QLabel] = {}
        self.browse_buttons: dict[str, QPushButton] = {}
        self.setWindowTitle("Trajectory, Entries and Sector Demand")
        self.resize(1350, 800)
        self.build_ui()
        self.apply_style()
        self.show_files_page()
    def build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(28, 22, 28, 26)
        layout.setSpacing(0)
        title = QLabel("Trajectory, Entries and Sector Demand")
        title.setObjectName("title")
        subtitle = QLabel("Airspace traffic and sector demand analysis")
        subtitle.setObjectName("subtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(18)
        layout.addWidget(self.create_top_nav())
        layout.addSpacing(16)
        self.pages = QStackedWidget()
        # Files is deliberately the first page in the workflow.
        self.files_page = self.create_files_page()
        self.overview_page = self.create_overview_page()
        self.pages.addWidget(self.files_page)
        self.pages.addWidget(self.overview_page)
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
        group = QButtonGroup(self)
        group.setExclusive(True)
        group.addButton(self.files_button)
        group.addButton(self.overview_button)
        self.files_button.clicked.connect(self.show_files_page)
        self.overview_button.clicked.connect(self.show_overview_page)
        # Files appears before Overview.
        layout.addWidget(self.files_button)
        layout.addWidget(self.overview_button)
        layout.addStretch()
        return nav
    def show_files_page(self) -> None:
        self.pages.setCurrentWidget(self.files_page)
        self.files_button.setChecked(True)
    def show_overview_page(self) -> None:
        self.pages.setCurrentWidget(self.overview_page)
        self.overview_button.setChecked(True)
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
        hint = QLabel("ACCS limits the project to the control centres included in accs.txt.")
        hint.setObjectName("hint")
        self.default_files_button = QPushButton("Default files")
        self.default_files_button.clicked.connect(self.load_default_files)
        self.load_button = QPushButton("Load data")
        self.load_button.setObjectName("primaryButton")
        self.load_button.clicked.connect(self.load_data)
        bottom.addWidget(hint)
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
        data_dir = Path(__file__).resolve().parents[1] / "data"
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
            # Small fallback in case the project copy has a slightly
            # different filename but the same extension.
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
        controls_layout = QHBoxLayout(controls)
        controls_layout.setContentsMargins(18, 12, 18, 12)
        controls_layout.addWidget(QLabel("Date"))
        self.date_input = QDateEdit()
        self.date_input.setCalendarPopup(True)
        self.date_input.setDate(QDate.currentDate())
        self.date_input.dateChanged.connect(self.refresh_active_sectors)
        controls_layout.addWidget(self.date_input)
        controls_layout.addSpacing(12)
        controls_layout.addWidget(QLabel("Window"))
        self.window_input = QSpinBox()
        self.window_input.setRange(1, 180)
        self.window_input.setValue(60)
        self.window_input.setSuffix(" min")
        controls_layout.addWidget(self.window_input)
        controls_layout.addSpacing(12)
        controls_layout.addWidget(QLabel("Step"))
        self.step_input = QSpinBox()
        self.step_input.setRange(1, 60)
        self.step_input.setValue(5)
        self.step_input.setSuffix(" min")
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
        self.flight_level_input = QSpinBox()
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
        main_layout.addWidget(controls)
        content = QHBoxLayout()
        content.setSpacing(12)
        left_panel = QFrame()
        left_panel.setObjectName("panel")
        left_panel.setFixedWidth(330)
        left_layout = QVBoxLayout(left_panel)
        sector_title = QLabel("Sectors")
        sector_title.setObjectName("sectionTitle")
        left_layout.addWidget(sector_title)
        self.sector_search = QLineEdit()
        self.sector_search.setPlaceholderText("Find sector...")
        self.sector_search.textChanged.connect(self.filter_sector_table)
        left_layout.addWidget(self.sector_search)
        self.sector_table = QTableWidget()
        self.sector_table.setColumnCount(3)
        self.sector_table.setHorizontalHeaderLabels(["Sector", "Entries", "Capacity"])
        self.sector_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.sector_table.verticalHeader().setVisible(False)
        self.sector_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.sector_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.sector_table.itemSelectionChanged.connect(self.update_selected_sector)
        left_layout.addWidget(self.sector_table)
        self.selected_sector = QLabel("No sector selected")
        self.selected_sector.setObjectName("selectedSector")
        left_layout.addWidget(self.selected_sector)
        self.sector_info = QLabel("Entries: -\nCapacity: -\nCapacity used: -")
        self.sector_info.setObjectName("sectorInfo")
        left_layout.addWidget(self.sector_info)
        content.addWidget(left_panel)
        map_panel = QFrame()
        map_panel.setObjectName("mapPanel")
        map_layout = QVBoxLayout(map_panel)
        map_header = QHBoxLayout()
        map_title = QLabel("Sector map")
        map_title.setObjectName("sectionTitle")
        self.map_level_label = QLabel("FL350")
        self.map_level_label.setObjectName("mapLevelTag")
        active_legend = QLabel("● Active sector")
        active_legend.setObjectName("activeLegend")
        selected_legend = QLabel("● Selected")
        selected_legend.setObjectName("selectedLegend")
        fit_button = QPushButton("Fit")
        fit_button.setObjectName("mapButton")
        fit_button.setFixedWidth(55)
        map_header.addWidget(map_title)
        map_header.addSpacing(12)
        map_header.addWidget(self.map_level_label)
        map_header.addStretch()
        map_header.addWidget(active_legend)
        map_header.addSpacing(8)
        map_header.addWidget(selected_legend)
        map_header.addSpacing(10)
        attribution = QLabel("Map: Esri World Physical")
        attribution.setObjectName("mapAttribution")
        zoom_out_button = QPushButton("−")
        zoom_out_button.setObjectName("zoomButton")
        zoom_out_button.setFixedSize(34, 30)
        zoom_in_button = QPushButton("+")
        zoom_in_button.setObjectName("zoomButton")
        zoom_in_button.setFixedSize(34, 30)
        map_header.addWidget(attribution)
        map_header.addSpacing(10)
        map_header.addWidget(zoom_out_button)
        map_header.addWidget(zoom_in_button)
        map_header.addWidget(fit_button)
        map_layout.addLayout(map_header)
        self.sector_map = SectorMapView()
        self.sector_map.setObjectName("sectorMapView")
        self.sector_map.sector_clicked.connect(self.select_sector_from_map)
        zoom_out_button.clicked.connect(self.sector_map.zoom_out)
        zoom_in_button.clicked.connect(self.sector_map.zoom_in)
        fit_button.clicked.connect(self.sector_map.fit_to_sectors)
        map_layout.addWidget(self.sector_map, 1)
        content.addWidget(map_panel, 1)
        main_layout.addLayout(content, 1)
        timeline = QFrame()
        timeline.setObjectName("controls")
        timeline_layout = QHBoxLayout(timeline)
        timeline_layout.setContentsMargins(16, 10, 16, 10)
        previous_button = QPushButton("◀")
        next_button = QPushButton("▶")
        self.time_label = QLabel("10:00")
        self.time_label.setObjectName("timeLabel")
        self.time_slider = QSlider(Qt.Horizontal)
        self.time_slider.setRange(0, 24 * 60 - 1)
        self.time_slider.setValue(10 * 60)
        self.time_slider.valueChanged.connect(self.update_time)
        self.update_timeline_step(self.step_input.value())
        previous_button.clicked.connect(lambda: self.change_time(-1))
        next_button.clicked.connect(lambda: self.change_time(1))
        timeline_layout.addWidget(previous_button)
        timeline_layout.addWidget(next_button)
        timeline_layout.addSpacing(12)
        timeline_layout.addWidget(self.time_label)
        timeline_layout.addWidget(self.time_slider, 1)
        main_layout.addWidget(timeline)
        return page
    def load_data(self) -> None:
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
            self.update_load_progress(90, "Loading sector capacities...")
            self.capacities, invalid_capacities = read_capacities_from_csv(
                str(self.file_paths["CAPACITY"])
            )
            self.update_load_progress(97, "Preparing overview...")
            self.update_overview(invalid_capacities)
            self.update_load_progress(100, "Data loaded successfully")
            self.set_loading_state(False)
            self.show_overview_page()
        except Exception as error:
            self.set_loading_state(False)
            self.load_progress_label.setText("Error while loading data")
            QMessageBox.critical(self, "Error loading data", str(error))
    def update_overview(self, invalid_capacities: list[dict]) -> None:
        centres = sorted({acc_name for acc_name, _ in self.airspace.configurations})
        self.centre_input.blockSignals(True)
        self.centre_input.clear()
        self.centre_input.addItem("All centres")
        self.centre_input.addItems(centres)
        self.centre_input.blockSignals(False)
        dates = [
            segment.date_begin
            for trajectory in self.trajectories
            for segment in trajectory.segments
        ]
        if dates:
            first_date = min(dates)
            self.date_input.setDate(QDate(first_date.year, first_date.month, first_date.day))
        self.capacity_by_sector = {
            capacity.sector_name: capacity.hourly_capacity
            for capacity in self.capacities
        }
        tooltip_parts = [
            f"{len(self.airspace.elementary_sectors)} elementary sectors loaded",
            f"{len(self.airspace.collapsed_sectors)} collapsed sectors loaded",
            f"{len(self.trajectories)} trajectories loaded",
        ]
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
    def update_selected_sector(self) -> None:
        selected = self.sector_table.selectedItems()
        if not selected:
            self.sector_map.highlight_sector(None)
            return
        row = selected[0].row()
        sector = self.sector_table.item(row, 0).text()
        capacity = self.sector_table.item(row, 2).text()
        self.selected_sector.setText(sector)
        self.sector_info.setText(
            f"Flight level: FL{self.flight_level_input.value()}\n"
            f"Entries: -\nCapacity: {capacity}\nCapacity used: -"
        )
        self.sector_map.highlight_sector(sector)
    def select_sector_from_map(self, sector_name: str) -> None:
        for row in range(self.sector_table.rowCount()):
            item = self.sector_table.item(row, 0)
            if item is not None and item.text() == sector_name:
                if self.sector_table.isRowHidden(row):
                    self.sector_search.clear()
                self.sector_table.selectRow(row)
                self.sector_table.scrollToItem(item)
                return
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
    def refresh_active_sectors(self, *args) -> None:
        if self.airspace is None:
            return
        moment = self.selected_datetime()
        selected_centre = self.centre_input.currentText()
        acc_name = None if selected_centre == "All centres" else selected_centre
        flight_level = self.flight_level_input.value()
        active_sectors = self.airspace.active_sectors(moment, acc_name)
        visible_sectors = [
            sector
            for sector in active_sectors
            if any(
                volume.contains_level(flight_level)
                for volume in getattr(sector, "volumes", [])
            )
        ]
        visible_sectors.sort(key=lambda sector: sector.name)
        self.sector_table.clearSelection()
        self.sector_table.setRowCount(len(visible_sectors))
        for row, sector in enumerate(visible_sectors):
            capacity = self.capacity_by_sector.get(sector.name)
            self.sector_table.setItem(row, 0, QTableWidgetItem(sector.name))
            self.sector_table.setItem(row, 1, QTableWidgetItem("-"))
            self.sector_table.setItem(
                row,
                2,
                QTableWidgetItem("-" if capacity is None else str(capacity)),
            )
        self.filter_sector_table(self.sector_search.text())
        self.sector_map.set_sectors(visible_sectors, flight_level)
        self.map_level_label.setText(f"FL{flight_level}")
        self.selected_sector.setText("No sector selected")
        self.sector_info.setText(
            f"Flight level: FL{flight_level}\n"
            "Entries: -\nCapacity: -\nCapacity used: -"
        )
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
    def change_time(self, direction: int) -> None:
        step = self.step_input.value()
        value = self.time_slider.value() + direction * step
        value = max(0, min(24 * 60 - 1, value))
        self.time_slider.setValue(value)
    def update_time(self, minutes: int) -> None:
        step = self.step_input.value()
        snapped = round(minutes / step) * step
        snapped = max(0, min(24 * 60 - 1, snapped))
        if snapped != minutes:
            self.time_slider.blockSignals(True)
            self.time_slider.setValue(snapped)
            self.time_slider.blockSignals(False)
            minutes = snapped
        hours = minutes // 60
        mins = minutes % 60
        self.time_label.setText(f"{hours:02d}:{mins:02d}")
        self.refresh_active_sectors()
    def apply_style(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow {
                background: #f4f5f7;
            }
            QWidget {
                color: #111111;
                font-size: 13px;
            }
            QLabel#title {
                font-size: 28px;
                font-weight: 700;
            }
            QLabel#subtitle,
            QLabel#description,
            QLabel#hint,
            QLabel#status,
            QLabel#fileDescription {
                color: #5e6670;
            }
            QLabel#pageTitle {
                font-size: 21px;
                font-weight: 700;
            }
            QLabel#sectionTitle,
            QLabel#selectedSector {
                font-size: 16px;
                font-weight: 700;
            }
            QLabel#fileType {
                font-weight: 700;
                min-width: 65px;
            }
            QLabel#fileProgress {
                color: #4d5966;
                font-weight: 600;
            }
            QLabel#requiredTag,
            QLabel#optionalTag {
                border-radius: 9px;
                padding: 3px 8px;
                font-size: 11px;
                font-weight: 600;
            }
            QLabel#requiredTag {
                color: #205493;
                background: #e8f0fb;
            }
            QLabel#optionalTag {
                color: #5f6368;
                background: #eceff1;
            }
            QLabel#acceptedTag {
                color: #18794e;
                background: #dff3e7;
            }
            QLabel#loadProgressLabel {
                color: #5e6670;
                font-size: 12px;
                font-weight: 600;
            }
            QProgressBar#loadProgressBar {
                color: #111111;
                background: #e9edf2;
                border: 1px solid #d3d9e0;
                border-radius: 8px;
                text-align: center;
                font-size: 11px;
                font-weight: 700;
            }
            QProgressBar#loadProgressBar::chunk {
                background: #2563eb;
                border-radius: 7px;
            }
            QLabel#timeLabel {
                font-size: 15px;
                font-weight: 700;
                min-width: 48px;
            }
            QFrame#topNav,
            QFrame#panel,
            QFrame#controls,
            QFrame#mapPanel {
                background: white;
                border: 1px solid #d9dde2;
                border-radius: 7px;
            }
            QPushButton#navButton {
                color: #111111;
                background: transparent;
                border: none;
                border-radius: 5px;
                padding: 9px 18px;
                font-weight: 600;
            }
            QPushButton#navButton:checked {
                background: #e8eef8;
                color: #174ea6;
            }
            QPushButton {
                color: #111111;
                background: #f8f9fa;
                border: 1px solid #cbd1d8;
                border-radius: 5px;
                padding: 7px 12px;
            }
            QPushButton:hover {
                background: #eef0f2;
            }
            QPushButton#primaryButton {
                color: white;
                background: #2563eb;
                border: none;
                padding: 10px 22px;
                font-weight: 600;
            }
            QPushButton#primaryButton:hover {
                background: #1d4ed8;
            }
            QPushButton#browseButton {
                min-width: 80px;
            }
            QPushButton#mapButton {
                padding: 5px 10px;
                min-width: 45px;
            }
            QPushButton#zoomButton {
                color: #111111;
                background: white;
                border: 1px solid #cbd1d8;
                border-radius: 5px;
                padding: 0;
                font-size: 18px;
                font-weight: 600;
            }
            QPushButton#zoomButton:hover {
                background: #eef2f5;
            }
            QLabel#mapLevelTag {
                color: #174ea6;
                background: #e7f0fb;
                border-radius: 8px;
                padding: 4px 9px;
                font-weight: 700;
            }
            QLabel#activeLegend {
                color: #6f9fca;
                font-size: 11px;
                font-weight: 600;
            }
            QLabel#selectedLegend {
                color: #0b57d0;
                font-size: 11px;
                font-weight: 600;
            }
            QLabel#mapAttribution {
                color: #6b7280;
                font-size: 9px;
            }
            QGraphicsView#sectorMapView {
                background: #b8c8b0;
                border: 1px solid #d4dae1;
                border-radius: 6px;
            }
            QLineEdit,
            QComboBox,
            QDateEdit,
            QSpinBox {
                color: #111111;
                background: white;
                border: 1px solid #cbd1d8;
                border-radius: 5px;
                padding: 7px;
            }
            QComboBox {
                padding-right: 30px;
            }
            QComboBox::drop-down {
                width: 26px;
                border: none;
                border-left: 1px solid #d9dde2;
            }
            QComboBox QAbstractItemView {
                color: #111111;
                background: white;
                border: 1px solid #cbd1d8;
                selection-background-color: #e8eef8;
                selection-color: #111111;
                outline: 0;
                padding: 4px;
            }
            QComboBox QAbstractItemView::item {
                min-height: 28px;
                padding: 4px 8px;
            }
            QLineEdit:read-only {
                background: #fafafa;
            }
            QTableWidget {
                color: #111111;
                background: white;
                border: 1px solid #cbd1d8;
                gridline-color: #edf0f2;
                selection-background-color: #e8eef8;
                selection-color: #111111;
            }
            QHeaderView::section {
                color: #111111;
                background: #f1f3f5;
                border: none;
                border-bottom: 1px solid #d9dde2;
                padding: 7px;
                font-weight: 600;
            }
            QLabel#mapPlaceholder {
                color: #6b7280;
                background: #eef1f3;
                border: 1px dashed #c1c7cd;
                border-radius: 6px;
                font-size: 15px;
            }
            QSlider::groove:horizontal {
                height: 5px;
                background: #d7dce1;
                border-radius: 2px;
            }
            QSlider::handle:horizontal {
                width: 15px;
                margin: -5px 0;
                background: #4b5563;
                border-radius: 7px;
            }
            """
        )
